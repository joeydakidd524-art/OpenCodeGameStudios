import 'receipt_verify.dart';

class AuditSummary {
  final int receipts;
  final Map<String, int> decisions;
  final int approvedOrAllowed;
  final int denied;
  final Map<String, int> deniedReasons;
  final Map<String, int> totalsByAsset;
  final Map<String, int> rails;
  final Map<String, int> merchants;
  final int? firstIssuedAt;
  final int? lastIssuedAt;

  AuditSummary({
    required this.receipts,
    required this.decisions,
    required this.approvedOrAllowed,
    required this.denied,
    required this.deniedReasons,
    required this.totalsByAsset,
    required this.rails,
    required this.merchants,
    required this.firstIssuedAt,
    required this.lastIssuedAt,
  });
}

class AuditBundle {
  final int v;
  final int generatedAt;
  final bool verified;
  final List<String> errors;
  final AuditSummary summary;
  final List<ReceiptEntry> entries;

  AuditBundle({
    required this.v,
    required this.generatedAt,
    required this.verified,
    required this.errors,
    required this.summary,
    required this.entries,
  });
}

void _bump(Map<String, int> map, String key, [int amount = 1]) {
  map[key] = (map[key] ?? 0) + amount;
}

AuditSummary summarizeReceipts(List<ReceiptEntry> entries) {
  final decisions = <String, int>{};
  final deniedReasons = <String, int>{};
  final totalsByAsset = <String, int>{};
  final rails = <String, int>{};
  final merchants = <String, int>{};
  var approvedOrAllowed = 0;
  var denied = 0;
  int? first;
  int? last;

  for (final entry in entries) {
    final body = entry.body;
    _bump(decisions, body.policyDecision);
    _bump(rails, body.rail);
    _bump(merchants, body.merchant);
    if (body.policyDecision == 'denied') {
      denied += 1;
      if (body.deniedReason != null) _bump(deniedReasons, body.deniedReason!);
    } else {
      approvedOrAllowed += 1;
      _bump(totalsByAsset, body.asset, body.amount);
    }
    if (first == null || body.issuedAt < first) first = body.issuedAt;
    if (last == null || body.issuedAt > last) last = body.issuedAt;
  }

  return AuditSummary(
    receipts: entries.length,
    decisions: decisions,
    approvedOrAllowed: approvedOrAllowed,
    denied: denied,
    deniedReasons: deniedReasons,
    totalsByAsset: totalsByAsset,
    rails: rails,
    merchants: merchants,
    firstIssuedAt: first,
    lastIssuedAt: last,
  );
}

Future<AuditBundle> buildAuditBundle(
  List<dynamic> entriesRaw,
  List<int> publicKey, {
  int Function()? now,
}) async {
  final entries = entriesRaw
      .map((e) => e is ReceiptEntry ? e : ReceiptEntry.fromMap(e as Map<String, dynamic>))
      .toList();
  final verification = await verifyReceiptLog(entries, publicKey);
  final current = now ?? (() => DateTime.now().millisecondsSinceEpoch ~/ 1000);
  return AuditBundle(
    v: 1,
    generatedAt: current(),
    verified: verification.ok,
    errors: verification.errors,
    summary: summarizeReceipts(entries),
    entries: entries,
  );
}
