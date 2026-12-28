import 'package:http/http.dart' as http;

class ProxyResponse {
  final int status;
  final String body;
  ProxyResponse({required this.status, required this.body});
}

/// Send an HTTP request through the AgentPay Guard proxy, attaching the
/// Spend Token as `x-spend-token`.
Future<ProxyResponse> sendThroughProxy({
  required String baseUrl,
  required String token,
  required String method,
  required String path,
  Map<String, String>? headers,
  Object? body,
}) async {
  final uri = Uri.parse(baseUrl).resolve(path);
  final request = http.Request(method, uri);
  request.headers['x-spend-token'] = token;
  if (headers != null) {
    request.headers.addAll(headers);
  }
  if (body is String) {
    request.body = body;
  } else if (body != null) {
    request.body = body.toString();
  }
  final streamed = await request.send();
  final response = await http.Response.fromStream(streamed);
  return ProxyResponse(status: response.statusCode, body: response.body);
}
