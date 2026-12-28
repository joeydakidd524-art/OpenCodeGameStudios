import 'package:flutter/material.dart';

import 'screens/audit_screen.dart';
import 'screens/approval_dialog.dart';
import 'screens/proxy_flow_screen.dart';
import 'screens/token_verify_screen.dart';

void main() {
  runApp(const AgentPayGuardApp());
}

class AgentPayGuardApp extends StatelessWidget {
  const AgentPayGuardApp({super.key});

  @override
  Widget build(BuildContext context) {
    return MaterialApp(
      title: 'AgentPay Guard Mobile',
      home: Scaffold(
        appBar: AppBar(title: const Text('AgentPay Guard Mobile')),
        body: ListView(
          children: [
            ListTile(
              title: const Text('Token Verify'),
              onTap: () => Navigator.of(context).push(
                MaterialPageRoute(builder: (context) => const TokenVerifyScreen()),
              ),
            ),
            ListTile(
              title: const Text('Proxy Flow'),
              onTap: () => Navigator.of(context).push(
                MaterialPageRoute(builder: (context) => const ProxyFlowScreen()),
              ),
            ),
            ListTile(
              title: const Text('Approval'),
              onTap: () => showApprovalDialog(context),
            ),
            ListTile(
              title: const Text('Audit'),
              onTap: () => Navigator.of(context).push(
                MaterialPageRoute(builder: (context) => const AuditScreen()),
              ),
            ),
          ],
        ),
      ),
    );
  }
}
