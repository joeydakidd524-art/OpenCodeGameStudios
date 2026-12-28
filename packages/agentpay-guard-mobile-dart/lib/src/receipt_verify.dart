import 'dart:convert';
import 'dart:typed_data';

import 'package:crypto/crypto.dart' as crypto;
import 'package:cryptography/cryptography.dart';

import 'canonical_json.dart';

const String genesisHash = 'genesis';

class ReceiptBody {
  final int v;
  final String receiptId;
  final String agent;
  final String tokenNonce;
  final String merchant;
  final String resource;
  final int amount;
  final String asset;
  final String rail;
  final String? settlementRef;
  final String policyDecision;
  final String? deniedReason;
  final int issuedAt;

  ReceiptBody({
    required this.v,
    required this.receiptId,
    required this.agent,
    required this.tokenNonce,
    required this.merchant,
    required this.resource,
    required this.amount,
    required this.asset,
    required this.rail,
    this.settlementRef,
    required this.policyDecision,
    this.deniedReason,
    required this.issuedAt,
  });

  factory ReceiptBody.fromMap(Map<String, dynamic> map) {
    return ReceiptBody(
      v: map['v'] as int,
      receiptId: map['receipt_id'] as String,
      agent: map['agent'] as String,
      tokenNonce: map['token_nonce'] as String,
      merchant: map['merchant'] as String,
      resource: map['resource'] as String,
      amount: map['amount'] as int,
      asset: map['asset'] as String,
      rail: map['rail'] as String,
      settlementRef: map['settlement_ref'] as String?,
      policyDecision: map['policy_decision'] as String,
      deniedReason: map['denied_reason'] as String?,
      issuedAt: map['issued_at'] as int,
    );
  }

  Map<String, dynamic> toMap() {
    return {
      'v': v,
      'receipt_id': receiptId,
      'agent': agent,
      'token_nonce': tokenNonce,
      'merchant': merchant,
      'resource': resource,
      'amount': amount,
      'asset': asset,
      'rail': rail,
      'settlement_ref': settlementRef,
      'policy_decision': policyDecision,
      if (deniedReason != null) 'denied_reason': deniedReason,
      'issued_at': issuedAt,
    };
  }
}

class ReceiptEntry {
  final ReceiptBody body;
  final String prevHash;
  final String hash;
  final String signature;

  ReceiptEntry({
    required this.body,
    required this.prevHash,
    required this.hash,
    required this.signature,
  });

  factory ReceiptEntry.fromMap(Map<String, dynamic> map) {
    return ReceiptEntry(
      body: ReceiptBody.fromMap(map['body'] as Map<String, dynamic>),
      prevHash: map['prev_hash'] as String,
      hash: map['hash'] as String,
      signature: map['signature'] as String,
    );
  }
}

String _signingPayload(ReceiptBody body, String prevHash) {
  return canonicalJson({'body': body.toMap(), 'prev_hash': prevHash});
}

String receiptHash(ReceiptBody body, String prevHash) {
  final payload = _signingPayload(body, prevHash);
  return crypto.sha256.convert(utf8.encode(payload)).toString();
}

Uint8List _base64UrlDecode(String input) {
  var normalized = input.replaceAll('-', '+').replaceAll('_', '/');
  while (normalized.length % 4 != 0) {
    normalized += '=';
  }
  return Uint8List.fromList(base64.decode(normalized));
}

class ReceiptVerification {
  final bool ok;
  final List<String> errors;
  ReceiptVerification({required this.ok, required this.errors});
}

/// Verify a receipt log's hash chain and Ed25519 signatures.
Future<ReceiptVerification> verifyReceiptLog(
  List<dynamic> entriesRaw,
  List<int> publicKey,
) async {
  final entries = entriesRaw
      .map((e) => e is ReceiptEntry ? e : ReceiptEntry.fromMap(e as Map<String, dynamic>))
      .toList();
  final errors = <String>[];
  final algorithm = Ed25519();
  final pub = SimplePublicKey(Uint8List.fromList(publicKey), type: KeyPairType.ed25519);
  var expectedPrev = genesisHash;

  for (var index = 0; index < entries.length; index++) {
    final entry = entries[index];
    if (entry.prevHash != expectedPrev) {
      errors.add('entry $index: prev_hash does not match previous entry');
    }
    final payload = _signingPayload(entry.body, entry.prevHash);
    final expectedHash = crypto.sha256.convert(utf8.encode(payload)).toString();
    if (entry.hash != expectedHash) {
      errors.add('entry $index: hash mismatch');
    }
    var valid = false;
    try {
      final sig = Signature(_base64UrlDecode(entry.signature), publicKey: pub);
      valid = await algorithm.verify(utf8.encode(payload), signature: sig);
    } catch (_) {
      valid = false;
    }
    if (!valid) {
      errors.add('entry $index: signature invalid');
    }
    expectedPrev = entry.hash;
  }
  return ReceiptVerification(ok: errors.isEmpty, errors: errors);
}
