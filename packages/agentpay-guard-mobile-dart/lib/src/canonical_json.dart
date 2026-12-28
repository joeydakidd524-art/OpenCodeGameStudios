import 'dart:convert';

/// Deterministic JSON serialization: object keys sorted, arrays kept in order.
/// Mirrors packages/agentpay-guard/src/canonical.ts.
String canonicalJson(dynamic value) {
  if (value == null) return 'null';
  if (value is num || value is bool) return jsonEncode(value);
  if (value is String) return jsonEncode(value);
  if (value is List) {
    final items = value.map((item) => canonicalJson(item)).join(',');
    return '[$items]';
  }
  if (value is Map) {
    final keys = value.keys.map((k) => k.toString()).toList()..sort();
    final entries = keys
        .map((key) => '${jsonEncode(key)}:${canonicalJson(value[key])}')
        .join(',');
    return '{$entries}';
  }
  throw ArgumentError('Cannot canonicalize value of type ${value.runtimeType}');
}
