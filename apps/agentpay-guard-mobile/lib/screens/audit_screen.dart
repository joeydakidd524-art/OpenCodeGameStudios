import 'dart:convert';
import 'dart:io';

import 'package:flutter/material.dart';

import '../../../../packages/agentpay-guard-mobile-dart/lib/src/audit_verify.dart'
    show buildAuditBundle;

/// Screen for audit bundle loading and verification. The form state lives
/// in [_AuditForm] because loading the fixture and building the bundle is
/// asynchronous.
class AuditScreen extends StatelessWidget {
  const AuditScreen({super.key});

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('Audit')),
      body: const _AuditForm(),
    );
  }
}

/// Loads the fixture JSON and builds the audit bundle.
class _AuditForm extends StatefulWidget {
  const _AuditForm({super.key});

  @override
  State<_AuditForm> createState() => _AuditFormState();
}

class _AuditFormState extends State<_AuditForm> {
  String _status = 'Press "Load audit" to load the fixture.';
  String _summary = '';

  Future<void> _loadAudit() async {
    try {
      // The Dart logic package fixture is read directly from disk
      // (dart:io); on a device this would need an asset bundle instead.
      final fixturePath =
          '../../../../packages/agentpay-guard-mobile-dart/test/fixtures/agentpay-fixtures.json';
      final raw = await File(fixturePath).readAsString();
      final data = jsonDecode(raw) as Map<String, dynamic>;
      final entries = (data['entries'] as List).cast<dynamic>();
      final publicKeyHex = data['rawPublicKey'] as String;
      final publicKey = _decodeHex(publicKeyHex);
      if (publicKey == null) {
        setState(() {
          _status = 'Invalid fixture public key.';
        });
        return;
      }
      final dynamic bundle = await buildAuditBundle(entries, publicKey);
      setState(() {
        _status = 'verified: ${bundle.verified}';
        final summary = bundle.summary;
        _summary = 'receipts: ${summary.receipts}, '
            'approved_or_allowed: ${summary.approved_or_allowed}, '
            'denied: ${summary.denied}';
      });
    } catch (error) {
      setState(() {
        _status = 'error: $error';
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
          ElevatedButton(onPressed: _loadAudit, child: const Text('Load audit')),
          const SizedBox(height: 16.0),
          Text(_status),
          if (_summary.isNotEmpty) Text(_summary),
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
