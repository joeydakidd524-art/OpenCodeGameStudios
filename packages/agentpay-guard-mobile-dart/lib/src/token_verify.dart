import 'dart:convert';
import 'dart:typed_data';

import 'package:cryptography/cryptography.dart';


class TokenError implements Exception {
  final String code;
  final String? message;
  TokenError(this.code, [this.message]);

  @override
  String toString() => 'TokenError($code${message == null ? '' : ': $message'})';
}

class SpendTokenClaims {
  final int v;
  final String iss;
  final String sub;
  final String aud;
  final int budgetMax;
  final int perTxMax;
  final int approveOver;
  final List<String> allow;
  final List<String>? deny;
  final int expires;
  final String nonce;
  final String? purpose;

  SpendTokenClaims({
    required this.v,
    required this.iss,
    required this.sub,
    required this.aud,
    required this.budgetMax,
    required this.perTxMax,
    required this.approveOver,
    required this.allow,
    this.deny,
    required this.expires,
    required this.nonce,
    this.purpose,
  });

  factory SpendTokenClaims.fromMap(Map<String, dynamic> map) {
    return SpendTokenClaims(
      v: map['v'] as int,
      iss: map['iss'] as String,
      sub: map['sub'] as String,
      aud: map['aud'] as String,
      budgetMax: map['budget_max'] as int,
      perTxMax: map['per_tx_max'] as int,
      approveOver: map['approve_over'] as int,
      allow: (map['allow'] as List).cast<String>(),
      deny: map['deny'] == null ? null : (map['deny'] as List).cast<String>(),
      expires: map['expires'] as int,
      nonce: map['nonce'] as String,
      purpose: map['purpose'] as String?,
    );
  }

  Map<String, dynamic> toMap() {
    return {
      'v': v,
      'iss': iss,
      'sub': sub,
      'aud': aud,
      'budget_max': budgetMax,
      'per_tx_max': perTxMax,
      'approve_over': approveOver,
      'allow': allow,
      if (deny != null) 'deny': deny,
      'expires': expires,
      'nonce': nonce,
      if (purpose != null) 'purpose': purpose,
    };
  }
}

bool _isNonNegativeInt(dynamic value) {
  return value is int && value >= 0;
}

void validateClaims(SpendTokenClaims claims) {
  if (claims.v != 1) {
    throw TokenError('unsupported_version', 'Unsupported token version');
  }
  if (claims.iss.isEmpty) {
    throw TokenError('malformed_payload', 'Token iss must be a non-empty string');
  }
  if (claims.sub.isEmpty) {
    throw TokenError('malformed_payload', 'Token sub must be a non-empty string');
  }
  if (claims.aud.isEmpty) {
    throw TokenError('malformed_payload', 'Token aud must be a non-empty string');
  }
  if (!_isNonNegativeInt(claims.budgetMax)) {
    throw TokenError('malformed_payload', 'Token budget_max must be a non-negative integer');
  }
  if (!_isNonNegativeInt(claims.perTxMax)) {
    throw TokenError('malformed_payload', 'Token per_tx_max must be a non-negative integer');
  }
  if (!_isNonNegativeInt(claims.approveOver)) {
    throw TokenError('malformed_payload', 'Token approve_over must be a non-negative integer');
  }
  // allow must be list of strings (already typed)
  if (claims.expires <= 0) {
    throw TokenError('malformed_payload', 'Token expires must be a positive unix timestamp');
  }
  if (claims.nonce.isEmpty) {
    throw TokenError('malformed_payload', 'Token nonce must be a non-empty string');
  }
}

void _validateClaimsMap(Map<String, dynamic> map) {
  if (map['v'] != 1) {
    throw TokenError('unsupported_version', 'Unsupported token version');
  }
  String requireNonEmptyString(String field) {
    final v = map[field];
    if (v is! String || v.isEmpty) {
      throw TokenError('malformed_payload', 'Token $field must be a non-empty string');
    }
    return v;
  }

  requireNonEmptyString('iss');
  requireNonEmptyString('sub');
  requireNonEmptyString('aud');
  for (final field in ['budget_max', 'per_tx_max', 'approve_over']) {
    final v = map[field];
    if (v is! int || v < 0) {
      throw TokenError('malformed_payload', 'Token $field must be a non-negative integer');
    }
  }
  final allow = map['allow'];
  if (allow is! List || allow.any((e) => e is! String)) {
    throw TokenError('malformed_payload', 'Token allow must be an array of strings');
  }
  final deny = map['deny'];
  if (deny != null && (deny is! List || deny.any((e) => e is! String))) {
    throw TokenError('malformed_payload', 'Token deny must be an array of strings');
  }
  final expires = map['expires'];
  if (expires is! int || expires <= 0) {
    throw TokenError('malformed_payload', 'Token expires must be a positive unix timestamp');
  }
  requireNonEmptyString('nonce');
  final purpose = map['purpose'];
  if (purpose != null && purpose is! String) {
    throw TokenError('malformed_payload', 'Token purpose must be a string');
  }
}

Uint8List _base64UrlDecode(String input) {
  // base64Url.decode expects padded; normalize.
  var normalized = input.replaceAll('-', '+').replaceAll('_', '/');
  while (normalized.length % 4 != 0) {
    normalized += '=';
  }
  return Uint8List.fromList(base64.decode(normalized));
}

/// Verify a Spend Token (base64url(payload).base64url(signature)) using an
/// Ed25519 public key (raw 32 bytes). Returns the verified claims.
Future<SpendTokenClaims> verifyToken(String token, List<int> publicKey) async {
  final parts = token.split('.');
  if (parts.length != 2 || parts[0].isEmpty || parts[1].isEmpty) {
    throw TokenError('malformed_token', 'Token must have the form payload.signature');
  }
  final payloadB64 = parts[0];
  final Uint8List signatureBytes;
  try {
    signatureBytes = _base64UrlDecode(parts[1]);
  } catch (_) {
    throw TokenError('malformed_token', 'Token signature is not valid base64url');
  }

  final message = Uint8List.fromList(utf8.encode(payloadB64));
  final algorithm = Ed25519();
  final sig = Signature(
    signatureBytes,
    publicKey: SimplePublicKey(Uint8List.fromList(publicKey), type: KeyPairType.ed25519),
  );
  bool ok;
  try {
    ok = await algorithm.verify(message, signature: sig);
  } catch (_) {
    ok = false;
  }
  if (!ok) {
    throw TokenError('bad_signature', 'Token signature is invalid');
  }

  final Map<String, dynamic> map;
  try {
    final payloadJson = utf8.decode(_base64UrlDecode(payloadB64));
    final decoded = jsonDecode(payloadJson);
    if (decoded is! Map<String, dynamic>) {
      throw TokenError('malformed_payload', 'Token payload is not a JSON object');
    }
    map = decoded;
  } on TokenError {
    rethrow;
  } catch (_) {
    throw TokenError('malformed_payload', 'Token payload is not valid JSON');
  }
  _validateClaimsMap(map);
  return SpendTokenClaims.fromMap(map);
}
