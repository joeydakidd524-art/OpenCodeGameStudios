import 'package:flutter/material.dart';

import '../../../../packages/agentpay-guard-mobile-dart/lib/src/token_verify.dart'
    show TokenError, verifyToken;

/// Screen for offline spend token verification (Ed25519 signature check plus
/// claim schema validation). The form state lives in [_TokenVerifyForm]
/// because verification is asynchronous.
class TokenVerifyScreen extends StatelessWidget {
  const TokenVerifyScreen({super.key});

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('Token Verify')),
      body: const _TokenVerifyForm(),
    );
  }
}

/// Text fields for the token's public key (hex) and the token itself.
class _TokenVerifyForm extends StatefulWidget {
  const _TokenVerifyForm({super.key});

  @override
  State<_TokenVerifyForm> createState() => _TokenVerifyFormState();
}

class _TokenVerifyFormState extends State<_TokenVerifyForm> {
  final TextEditingController _publicKeyController = TextEditingController();
  final TextEditingController _tokenController = TextEditingController();
  String _result = 'Enter a public key (hex) and a token.';

  @override
  void dispose() {
    _publicKeyController.dispose();
    _tokenController.dispose();
    super.dispose();
  }

  Future<void> _verify() async {
    final keyHex = _publicKeyController.text.trim();
    final token = _tokenController.text.trim();
    if (keyHex.isEmpty || token.isEmpty) {
      setState(() {
        _result = 'Enter a public key (hex) and a token.';
      });
      return;
    }
    final publicKey = _decodeHex(keyHex);
    if (publicKey == null) {
      setState(() {
        _result = 'Invalid public key: not a hex string.';
      });
      return;
    }
    try {
      final claims = await verifyToken(token, publicKey);
      setState(() {
        _result = 'valid: ${claims.iss} / ${claims.sub}';
      });
    } on TokenError catch (error) {
      setState(() {
        _result = 'invalid: ${error.code}';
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
            controller: _publicKeyController,
            decoration: const InputDecoration(labelText: 'Public key (hex)'),
          ),
          const SizedBox(height: 8.0),
          TextField(
            controller: _tokenController,
            decoration: const InputDecoration(labelText: 'Token'),
            onSubmitted: (_) => _verify(),
          ),
          const SizedBox(height: 8.0),
          ElevatedButton(onPressed: _verify, child: const Text('Verify')),
          const SizedBox(height: 16.0),
          Text(_result),
        ],
      ),
    );
  }
}

/// Decode a hex string into a list of bytes.
List<int>? _decodeHex(String hex) {
  final clean = hex.replaceAll(RegExp(r'[^0-9a-fA-F]'), '');
  if (clean.isEmpty || clean.length % 2 != 0) {
    return null;
  }
  final bytes = <int>[];
  for (var i = 0; i < clean.length; i += 2) {
    final byte = int.tryParse(clean.substring(i, i + 2), radix: 16);
    if (byte == null) {
      return null;
    }
    bytes.add(byte);
  }
  return bytes;
}
