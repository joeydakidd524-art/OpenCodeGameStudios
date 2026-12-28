import 'dart:convert';
import 'dart:io';

import 'package:test/test.dart';

import '../lib/src/audit_verify.dart';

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
  test('buildAuditBundle summarizes a verified fixture log', () async {
    final fixture = _loadFixture();
    final entries = (fixture['entries'] as List).cast<dynamic>();
    final pub = _hexToBytes(fixture['rawPublicKey'] as String);

    final bundle = await buildAuditBundle(entries, pub, now: () => 1700000001);
    expect(bundle.verified, true);
    expect(bundle.errors, isEmpty);
    expect(bundle.generatedAt, 1700000001);
    expect(bundle.summary.receipts, 3);
    expect(bundle.summary.decisions, {'allowed': 2, 'denied': 1});
    expect(bundle.summary.approvedOrAllowed, 2);
    expect(bundle.summary.denied, 1);
    expect(bundle.summary.totalsByAsset, {'USDC': 325});
    expect(bundle.summary.rails, {'eip155:84532': 3});
    expect(bundle.summary.merchants, {'fixture-merchant': 3});
    expect(bundle.summary.firstIssuedAt, 1700000000);
    expect(bundle.summary.lastIssuedAt, 1700000000);
  });
}
