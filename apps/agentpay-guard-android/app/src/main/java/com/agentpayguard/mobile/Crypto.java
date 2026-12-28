package com.agentpayguard.mobile;

import org.json.JSONArray;
import org.json.JSONObject;
import org.json.JSONTokener;

import java.nio.charset.StandardCharsets;
import java.security.KeyFactory;
import java.security.MessageDigest;
import java.security.PublicKey;
import java.security.Signature;
import java.security.spec.X509EncodedKeySpec;
import java.util.ArrayList;
import java.util.Base64;
import java.util.Collections;
import java.util.Iterator;
import java.util.List;

public class Crypto {

    // SPKI DER prefix for Ed25519 public key (RFC 8410): 12 bytes + 32-byte raw key.
    private static final byte[] ED25519_SPKI_PREFIX = new byte[] {
        0x30, 0x2a, 0x30, 0x05, 0x06, 0x03, 0x2b, 0x65, 0x70, 0x03, 0x21, 0x00
    };

    public static String verifyTokenJson(String token, String publicKeyHex) {
        try {
            Object result = verifyToken(token, publicKeyHex);
            JSONObject out = new JSONObject();
            out.put("ok", true);
            out.put("claims", result);
            return out.toString();
        } catch (TokenError e) {
            return errorJson(e.code, e.getMessage());
        } catch (Exception e) {
            return errorJson("bad_signature", "Token verification failed");
        }
    }

    public static String verifyReceiptLogJson(String entriesJson, String publicKeyHex) {
        try {
            JSONArray entries = new JSONArray(entriesJson);
            PublicKey pub = publicKeyFromHex(publicKeyHex);
            JSONArray errors = new JSONArray();
            String expectedPrev = "genesis";
            for (int i = 0; i < entries.length(); i++) {
                JSONObject entry = entries.getJSONObject(i);
                JSONObject body = entry.getJSONObject("body");
                String prevHash = entry.getString("prev_hash");
                String hash = entry.getString("hash");
                String sig = entry.getString("signature");

                if (!prevHash.equals(expectedPrev)) {
                    errors.put("entry " + i + ": prev_hash does not match previous entry");
                }
                String payload = signingPayload(body, prevHash);
                String expectedHash = sha256Hex(payload);
                if (!hash.equals(expectedHash)) {
                    errors.put("entry " + i + ": hash mismatch");
                }
                boolean valid = verifyEd25519(payload.getBytes(StandardCharsets.UTF_8), base64UrlDecode(sig), pub);
                if (!valid) {
                    errors.put("entry " + i + ": signature invalid");
                }
                expectedPrev = hash;
            }
            JSONObject out = new JSONObject();
            out.put("ok", errors.length() == 0);
            out.put("errors", errors);
            return out.toString();
        } catch (Exception e) {
            return errorJson("verify_error", "Receipt verification failed: " + e.getMessage());
        }
    }

    public static String buildAuditBundleJson(String entriesJson, String publicKeyHex, String nowEpochSec) {
        try {
            String verificationJson = verifyReceiptLogJson(entriesJson, publicKeyHex);
            JSONObject verification = new JSONObject(verificationJson);
            JSONArray entries = new JSONArray(entriesJson);
            JSONObject summary = summarize(entries);
            JSONObject out = new JSONObject();
            out.put("v", 1);
            long now = System.currentTimeMillis() / 1000;
            try { if (nowEpochSec != null && !nowEpochSec.isEmpty()) now = Long.parseLong(nowEpochSec); } catch (Exception ignored) {}
            out.put("generated_at", now);
            out.put("verified", verification.optBoolean("ok", false));
            out.put("errors", verification.optJSONArray("errors"));
            out.put("summary", summary);
            out.put("entries", entries);
            return out.toString();
        } catch (Exception e) {
            return errorJson("audit_error", "Audit failed: " + e.getMessage());
        }
    }

    private static JSONObject verifyToken(String token, String publicKeyHex) throws Exception {
        if (token == null) throw new TokenError("malformed_token", "Token must be a string");
        String[] parts = token.split("\\.", -1);
        if (parts.length != 2 || parts[0].isEmpty() || parts[1].isEmpty()) {
            throw new TokenError("malformed_token", "Token must have the form payload.signature");
        }
        String payloadB64 = parts[0];
        byte[] sig = base64UrlDecode(parts[1]);
        PublicKey pub = publicKeyFromHex(publicKeyHex);
        boolean ok = verifyEd25519(payloadB64.getBytes(StandardCharsets.UTF_8), sig, pub);
        if (!ok) throw new TokenError("bad_signature", "Token signature is invalid");

        String payloadJson = new String(base64UrlDecode(payloadB64), StandardCharsets.UTF_8);
        Object decoded = new JSONTokener(payloadJson).nextValue();
        if (!(decoded instanceof JSONObject)) {
            throw new TokenError("malformed_payload", "Token payload is not a JSON object");
        }
        JSONObject claims = (JSONObject) decoded;
        validateClaims(claims);
        return claims;
    }

    private static void validateClaims(JSONObject c) throws TokenError {
        if (!c.has("v") || c.optInt("v", -1) != 1) {
            // distinguish missing/wrong type vs unsupported version
            Object v = c.opt("v");
            if (v instanceof Integer && ((Integer) v) != 1) throw new TokenError("unsupported_version", "Unsupported token version");
            if (!(v instanceof Integer)) throw new TokenError("unsupported_version", "Unsupported token version");
        }
        requireNonEmptyString(c, "iss");
        requireNonEmptyString(c, "sub");
        requireNonEmptyString(c, "aud");
        requireNonNegativeInt(c, "budget_max");
        requireNonNegativeInt(c, "per_tx_max");
        requireNonNegativeInt(c, "approve_over");
        requireStringArray(c, "allow");
        if (c.has("deny")) {
            Object deny = c.opt("deny");
            if (!(deny instanceof JSONArray)) throw new TokenError("malformed_payload", "Token deny must be an array of strings");
            JSONArray arr = (JSONArray) deny;
            for (int i = 0; i < arr.length(); i++) {
                if (!(arr.opt(i) instanceof String)) throw new TokenError("malformed_payload", "Token deny must be an array of strings");
            }
        }
        Object expires = c.opt("expires");
        if (!(expires instanceof Integer) && !(expires instanceof Long)) {
            throw new TokenError("malformed_payload", "Token expires must be a positive unix timestamp");
        }
        long exp = ((Number) expires).longValue();
        if (exp <= 0) throw new TokenError("malformed_payload", "Token expires must be a positive unix timestamp");
        requireNonEmptyString(c, "nonce");
        if (c.has("purpose") && !(c.opt("purpose") instanceof String)) {
            throw new TokenError("malformed_payload", "Token purpose must be a string");
        }
    }

    private static void requireNonEmptyString(JSONObject c, String field) throws TokenError {
        Object v = c.opt(field);
        if (!(v instanceof String) || ((String) v).isEmpty()) {
            throw new TokenError("malformed_payload", "Token " + field + " must be a non-empty string");
        }
    }

    private static void requireNonNegativeInt(JSONObject c, String field) throws TokenError {
        Object v = c.opt(field);
        if (!(v instanceof Integer) && !(v instanceof Long)) {
            throw new TokenError("malformed_payload", "Token " + field + " must be a non-negative integer");
        }
        long n = ((Number) v).longValue();
        if (n < 0 || n > Integer.MAX_VALUE) {
            // allow long but must be non-negative integer; Node uses safe integer
            if (n < 0) throw new TokenError("malformed_payload", "Token " + field + " must be a non-negative integer");
        }
    }

    private static void requireStringArray(JSONObject c, String field) throws TokenError {
        Object v = c.opt(field);
        if (!(v instanceof JSONArray)) throw new TokenError("malformed_payload", "Token " + field + " must be an array of strings");
        JSONArray arr = (JSONArray) v;
        for (int i = 0; i < arr.length(); i++) {
            if (!(arr.opt(i) instanceof String)) throw new TokenError("malformed_payload", "Token " + field + " must be an array of strings");
        }
    }

    private static String signingPayload(JSONObject body, String prevHash) throws Exception {
        JSONObject obj = new JSONObject();
        obj.put("body", body);
        obj.put("prev_hash", prevHash);
        return canonicalJson(obj);
    }

    private static String sha256Hex(String input) throws Exception {
        MessageDigest md = MessageDigest.getInstance("SHA-256");
        byte[] digest = md.digest(input.getBytes(StandardCharsets.UTF_8));
        StringBuilder sb = new StringBuilder();
        for (byte b : digest) sb.append(String.format("%02x", b));
        return sb.toString();
    }

    private static boolean verifyEd25519(byte[] message, byte[] signature, PublicKey pub) {
        try {
            Signature sig = Signature.getInstance("Ed25519");
            sig.initVerify(pub);
            sig.update(message);
            return sig.verify(signature);
        } catch (Exception e) {
            return false;
        }
    }

    private static PublicKey publicKeyFromHex(String hex) throws Exception {
        byte[] raw = hexToBytes(hex);
        byte[] spki = new byte[ED25519_SPKI_PREFIX.length + raw.length];
        System.arraycopy(ED25519_SPKI_PREFIX, 0, spki, 0, ED25519_SPKI_PREFIX.length);
        System.arraycopy(raw, 0, spki, ED25519_SPKI_PREFIX.length, raw.length);
        KeyFactory kf = KeyFactory.getInstance("Ed25519");
        return kf.generatePublic(new X509EncodedKeySpec(spki));
    }

    private static byte[] base64UrlDecode(String input) {
        String normalized = input.replace('-', '+').replace('_', '/');
        while (normalized.length() % 4 != 0) normalized += "=";
        return Base64.getDecoder().decode(normalized);
    }

    private static byte[] hexToBytes(String hex) {
        String clean = hex.replaceAll("[^0-9a-fA-F]", "");
        byte[] out = new byte[clean.length() / 2];
        for (int i = 0; i < out.length; i++) {
            out[i] = (byte) Integer.parseInt(clean.substring(i * 2, i * 2 + 2), 16);
        }
        return out;
    }

    private static String canonicalJson(Object value) throws Exception {
        if (value == null || value == JSONObject.NULL) return "null";
        if (value instanceof Boolean) return ((Boolean) value) ? "true" : "false";
        if (value instanceof Number) {
            if (value instanceof Integer || value instanceof Long || value instanceof Short || value instanceof Byte) {
                return Long.toString(((Number) value).longValue());
            }
            double d = ((Number) value).doubleValue();
            if (Double.isFinite(d) && d == Math.rint(d) && Math.abs(d) <= 9_007_199_254_740_991L) {
                return Long.toString((long) d);
            }
            // fallback: use JSONObject.numberToString behavior
            return JSONObject.numberToString((Number) value);
        }
        if (value instanceof String) return JSONObject.quote((String) value);
        if (value instanceof JSONArray) {
            JSONArray arr = (JSONArray) value;
            StringBuilder sb = new StringBuilder();
            sb.append('[');
            for (int i = 0; i < arr.length(); i++) {
                if (i > 0) sb.append(',');
                sb.append(canonicalJson(arr.get(i)));
            }
            sb.append(']');
            return sb.toString();
        }
        if (value instanceof JSONObject) {
            JSONObject obj = (JSONObject) value;
            List<String> keys = new ArrayList<String>();
            Iterator<String> it = obj.keys();
            while (it.hasNext()) keys.add(it.next());
            Collections.sort(keys);
            StringBuilder sb = new StringBuilder();
            sb.append('{');
            boolean first = true;
            for (String key : keys) {
                if (!first) sb.append(',');
                first = false;
                sb.append(JSONObject.quote(key));
                sb.append(':');
                sb.append(canonicalJson(obj.get(key)));
            }
            sb.append('}');
            return sb.toString();
        }
        // Fallback for unexpected types
        return JSONObject.quote(String.valueOf(value));
    }

    private static JSONObject summarize(JSONArray entries) throws Exception {
        JSONObject decisions = new JSONObject();
        JSONObject deniedReasons = new JSONObject();
        JSONObject totalsByAsset = new JSONObject();
        JSONObject rails = new JSONObject();
        JSONObject merchants = new JSONObject();
        int approvedOrAllowed = 0;
        int denied = 0;
        Long first = null;
        Long last = null;

        for (int i = 0; i < entries.length(); i++) {
            JSONObject body = entries.getJSONObject(i).getJSONObject("body");
            String decision = body.optString("policy_decision");
            String rail = body.optString("rail");
            String merchant = body.optString("merchant");
            String asset = body.optString("asset");
            long amount = body.optLong("amount", 0);
            long issuedAt = body.optLong("issued_at", 0);

            bump(decisions, decision, 1);
            bump(rails, rail, 1);
            bump(merchants, merchant, 1);
            if ("denied".equals(decision)) {
                denied++;
                if (body.has("denied_reason") && !body.isNull("denied_reason")) {
                    bump(deniedReasons, body.optString("denied_reason"), 1);
                }
            } else {
                approvedOrAllowed++;
                bump(totalsByAsset, asset, amount);
            }
            if (first == null || issuedAt < first) first = issuedAt;
            if (last == null || issuedAt > last) last = issuedAt;
        }

        JSONObject summary = new JSONObject();
        summary.put("receipts", entries.length());
        summary.put("decisions", decisions);
        summary.put("approved_or_allowed", approvedOrAllowed);
        summary.put("denied", denied);
        summary.put("denied_reasons", deniedReasons);
        summary.put("totals_by_asset", totalsByAsset);
        summary.put("rails", rails);
        summary.put("merchants", merchants);
        summary.put("first_issued_at", first == null ? JSONObject.NULL : first);
        summary.put("last_issued_at", last == null ? JSONObject.NULL : last);
        return summary;
    }

    private static void bump(JSONObject obj, String key, long amount) throws Exception {
        long cur = obj.optLong(key, 0);
        obj.put(key, cur + amount);
    }

    private static String errorJson(String code, String message) {
        try {
            JSONObject out = new JSONObject();
            out.put("ok", false);
            out.put("error", code);
            out.put("message", message);
            return out.toString();
        } catch (Exception e) {
            return "{\"ok\":false,\"error\":\"internal_error\"}";
        }
    }

    static class TokenError extends Exception {
        final String code;
        TokenError(String code, String message) { super(message); this.code = code; }
    }
}
