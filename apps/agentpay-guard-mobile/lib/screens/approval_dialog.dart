import 'package:flutter/material.dart';

/// Placeholder approval dialog with Approve and Reject actions.
class ApprovalDialog extends StatelessWidget {
  const ApprovalDialog({super.key});

  @override
  Widget build(BuildContext context) {
    return AlertDialog(
      title: const Text('Approval required'),
      content: const Text('Do you approve this action?'),
      actions: [
        TextButton(
          onPressed: () => Navigator.of(context).pop(false),
          child: const Text('Reject'),
        ),
        TextButton(
          onPressed: () => Navigator.of(context).pop(true),
          child: const Text('Approve'),
        ),
      ],
    );
  }
}

/// Shows the [ApprovalDialog] and returns true when Approve is tapped,
/// false when Reject is tapped.
Future<bool?> showApprovalDialog(BuildContext context) {
  return showDialog<bool>(
    context: context,
    builder: (dialogContext) => const ApprovalDialog(),
  );
}
