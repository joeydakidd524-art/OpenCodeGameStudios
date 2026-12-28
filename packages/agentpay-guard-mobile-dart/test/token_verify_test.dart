import 'dart:convert';
import 'dart:io';

import 'package:test/test.dart';

import '../lib/src/token_verify.dart';

List<int> _hexToBytes(String hex) {
  final out = <int>[];
  for (var i = 0; i < hex.length; i += 2) {
    out.add(int.parse(hex.substring(i, i + 2), radix: 16));
  }
  return out;
}

Map<String, dynamic> _loadFixture() {
  final raw = File('test/fixtures/agentpay-fixtures.json').readAsStringSync();
  return jsonDecode(raw) as Map<String, dynamic>;
}

void main() {
  test('verifyToken verifies a valid fixture token', () async {
    final fixture = _loadFixture();
    final token = fixture['token'] as String;
    final pub = _hexToBytes(fixture['rawPublicKey'] as String);

    final claims = await verifyToken(token, pub);
    expect(claims.v, 1);
    expect(claims.iss, 'fixture-issuer');
    expect(claims.sub, 'fixture-agent');
    expect(claims.aud, 'fixture-scope');
    expect(claims.budgetMax, 1000);
    expect(claims.perTxMax, 500);
    expect(claims.allow, ['fixture-merchant']);
    expect(claims.approveOver, 100);
    expect(claims.expires, 4102444800);
    expect(claims.nonce, 'fixture-nonce');
    expect(claims.purpose, 'fixture');
  });

  test('verifyToken rejects a tampered payload', () async {
    final fixture = _loadFixture();
    final token = fixture['token'] as String;
    final pub = _hexToBytes(fixture['rawPublicKey'] as String);
    final parts = token.split('.');
    final tamperedPayload = base64Url.encode(utf8.encode(jsonEncode({
      'v': 1,
      'iss': 'fixture-issuer',
      'sub': 'fixture-agent',
      'aud': 'fixture-scope',
      'budget_max': 999999,
      'per_tx_max': 500,
      'allow': ['fixture-merchant'],
      'approve_over': 100,
      'expires': 4102444800,
      'nonce': 'fixture-nonce',
      'purpose': 'fixture',
    }))).replaceAll('=', '');
    final forged = '$tamperedPayload.${parts[1]}';
    await expectLater(
      () => verifyToken(forged, pub),
      throwsA(isA<TokenError>().having((e) => e.code, 'code', 'bad_signature')),
    );
  });

  test('verifyToken rejects a token signed by a different key', () async {
    final fixture = _loadFixture();
    final token = fixture['token'] as String;
    // flip a byte in the public key
    final pub = _hexToBytes(fixture['rawPublicKey'] as String);
    pub[0] = pub[0] ^ 0xff;
    await expectLater(
      () => verifyToken(token, pub),
      throwsA(isA<TokenError>().having((e) => e.code, 'code', 'bad_signature')),
    );
  });

  test('verifyToken rejects malformed tokens', () async {
    final fixture = _loadFixture();
    final pub = _hexToBytes(fixture['rawPublicKey'] as String);
    await expectLater(
      () => verifyToken('not-a-token', pub),
      throwsA(isA<TokenError>().having((e) => e.code, 'code', 'malformed_token')),
    );
  });

  test('validateClaims rejects invalid values', () {
    expect(
      () => _validateClaimsMapForTest({'v': 2, 'iss': 'i', 'sub': 's', 'aud': 'a', 'budget_max': 1, 'per_tx_max': 1, 'approve_over': 0, 'allow': <String>[], 'expires': 1, 'nonce': 'n'}),
      throwsA(isA<TokenError>().having((e) => e.code, 'code', 'unsupported_version')),
    );
    expect(
      () => _validateClaimsMapForTest({'v': 1, 'iss': 'i', 'sub': 's', 'aud': 'a', 'budget_max': -1, 'per_tx_max': 1, 'approve_over': 0, 'allow': <String>[], 'expires': 1, 'nonce': 'n'}),
      throwsA(isA<TokenError>().having((e) => e.code, 'code', 'malformed_payload')),
    );
  });
}

// Helper to exercise the map validation path through verifyToken-like checks
void _validateClaimsMapForTest(Map<String, dynamic> map) {
  // Mirror what verifyToken does: map validation
  // We reuse the public API by constructing a fake-signed token is awkward;
  // instead test the validateClaims on a constructed object where possible.
  // For version/budget, construct and validate.
  final claims = SpendTokenClaims(
    v: map['v'] as int,
    iss: map['iss'] as String,
    sub: map['sub'] as String,
    aud: map['aud'] as String,
    budgetMax: map['budget_max'] as int,
    perTxMax: map['per_tx_max'] as int,
    approveOver: map['approve_over'] as int,
    allow: (map['allow'] as List).cast<String>(),
    expires: map['expires'] as int,
    nonce: map['nonce'] as String,
  );
  validateClaims(claims);
}
