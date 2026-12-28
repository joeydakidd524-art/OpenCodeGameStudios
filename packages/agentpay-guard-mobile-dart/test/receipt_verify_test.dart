import 'dart:convert';
import 'dart:io';

import 'package:test/test.dart';

import '../lib/src/receipt_verify.dart';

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
  test('verifyReceiptLog verifies a valid fixture chain', () async {
    final fixture = _loadFixture();
    final entries = (fixture['entries'] as List).cast<dynamic>();
    final pub = _hexToBytes(fixture['rawPublicKey'] as String);

    final result = await verifyReceiptLog(entries, pub);
    expect(result.ok, true);
    expect(result.errors, isEmpty);
  });

  test('detects a tampered receipt body', () async {
    final fixture = _loadFixture();
    final entries =
        (jsonDecode(jsonEncode(fixture['entries'])) as List).cast<dynamic>();
    (entries[0] as Map<String, dynamic>)['body']['amount'] = 1;
    final pub = _hexToBytes(fixture['rawPublicKey'] as String);

    final result = await verifyReceiptLog(entries, pub);
    expect(result.ok, false);
    expect(result.errors.any((e) => e.contains('hash mismatch')), true);
    expect(result.errors.any((e) => e.contains('signature invalid')), true);
  });

  test('detects a broken chain', () async {
    final fixture = _loadFixture();
    final entries =
        (jsonDecode(jsonEncode(fixture['entries'])) as List).cast<dynamic>();
    (entries[1] as Map<String, dynamic>)['prev_hash'] = 'tampered';
    final pub = _hexToBytes(fixture['rawPublicKey'] as String);

    final result = await verifyReceiptLog(entries, pub);
    expect(result.ok, false);
    expect(result.errors.any((e) => e.contains('prev_hash')), true);
  });
}
