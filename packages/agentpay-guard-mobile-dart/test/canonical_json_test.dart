import 'package:test/test.dart';
import '../lib/src/canonical_json.dart';

void main() {
  test('canonicalJson sorts object keys and omits nothing for maps', () {
    final value = {
      'b': 1,
      'a': 2,
      'c': {'y': true, 'x': null},
    };
    expect(canonicalJson(value), '{"a":2,"b":1,"c":{"x":null,"y":true}}');
  });

  test('canonicalJson preserves array order and handles primitives', () {
    expect(canonicalJson([3, 'x', null, false]), '[3,"x",null,false]');
    expect(canonicalJson(null), 'null');
    expect(canonicalJson(true), 'true');
    expect(canonicalJson('hi'), '"hi"');
  });
}
