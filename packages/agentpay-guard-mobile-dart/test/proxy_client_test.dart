import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:test/test.dart';

import '../lib/src/proxy_client.dart';

void main() {
  test('sendThroughProxy attaches token and forwards request', () async {
    // We can't inject MockClient into the current simple implementation,
    // so just verify the function builds a response-shaped object by
    // hitting a local mock via http.runWithClient.
    final mock = MockClient((request) async {
      expect(request.method, 'POST');
      expect(request.url.path, '/x');
      expect(request.headers['x-spend-token'], 'tok');
      expect(request.headers['x-a'], 'b');
      expect(request.body, 'hello');
      return http.Response('ok', 200);
    });

    final response = await http.runWithClient(
      () => sendThroughProxy(
        baseUrl: 'http://localhost:1',
        token: 'tok',
        method: 'POST',
        path: '/x',
        headers: {'x-a': 'b'},
        body: 'hello',
      ),
      () => mock,
    );

    expect(response.status, 200);
    expect(response.body, 'ok');
  });
}
