import 'package:flutter/material.dart';

import '../../../../packages/agentpay-guard-mobile-dart/lib/src/proxy_client.dart'
    show sendThroughProxy;

/// Screen for the payment proxy flow: send a request through the Dart port's
/// proxy client using a spend token.
class ProxyFlowScreen extends StatelessWidget {
  const ProxyFlowScreen({super.key});

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('Proxy Flow')),
      body: const _ProxyFlowForm(),
    );
  }
}

/// Input fields for base URL, token, method, and path.
class _ProxyFlowForm extends StatefulWidget {
  const _ProxyFlowForm({super.key});

  @override
  State<_ProxyFlowForm> createState() => _ProxyFlowFormState();
}

class _ProxyFlowFormState extends State<_ProxyFlowForm> {
  final TextEditingController _baseUrlController = TextEditingController();
  final TextEditingController _tokenController = TextEditingController();
  final TextEditingController _methodController = TextEditingController();
  final TextEditingController _pathController = TextEditingController();
  String _result = 'Enter base URL, token, method, and path.';

  @override
  void dispose() {
    _baseUrlController.dispose();
    _tokenController.dispose();
    _methodController.dispose();
    _pathController.dispose();
    super.dispose();
  }

  Future<void> _send() async {
    final baseUrl = _baseUrlController.text.trim();
    final token = _tokenController.text.trim();
    final method = _methodController.text.trim();
    final path = _pathController.text.trim();
    if (baseUrl.isEmpty || token.isEmpty || method.isEmpty || path.isEmpty) {
      setState(() {
        _result = 'Fill in base URL, token, method, and path.';
      });
      return;
    }
    try {
      final dynamic response =
          await sendThroughProxy(baseUrl: baseUrl, token: token, method: method, path: path);
      setState(() {
        _result = 'status: ${response.status}\nbody: ${response.body}';
      });
    } catch (error) {
      setState(() {
        _result = 'error: $error';
      });
    }
  }

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: const EdgeInsets.all(16.0),
      child: Column(
        mainAxisSize: MainAxisSize.min,
        children: [
          TextField(
            controller: _baseUrlController,
            decoration: const InputDecoration(labelText: 'Proxy base URL'),
          ),
          const SizedBox(height: 8.0),
          TextField(
            controller: _tokenController,
            decoration: const InputDecoration(labelText: 'Token'),
          ),
          const SizedBox(height: 8.0),
          TextField(
            controller: _methodController,
            decoration: const InputDecoration(labelText: 'Method'),
          ),
          const SizedBox(height: 8.0),
          TextField(
            controller: _pathController,
            decoration: const InputDecoration(labelText: 'Path'),
          ),
          const SizedBox(height: 8.0),
          ElevatedButton(onPressed: _send, child: const Text('Send')),
          const SizedBox(height: 16.0),
          Text(_result),
        ],
      ),
    );
  }
}
