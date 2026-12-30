import { acceptStaffInvitation, previewStaffInvitation } from "./api";
import { AcceptInvite } from "./AcceptInvite";

export function StaffInvitePage({ onNavigate }: { onNavigate: (path: string) => void }) {
  return (
    <AcceptInvite
      kind="staff"
      icon="roles"
      title="Accept staff invite"
      intro={(i) => `${i.school_name} invited ${i.full_name} to join as ${i.role_name}.`}
      help="Open the link in your invitation email, or paste the invite token here."
      existingAccountHelp="You already have a TaleemOS account. Enter its current password to join this school."
      submitLabel="Join school"
      home="/choose-school"
      contextType="staff"
      preview={previewStaffInvitation}
      accept={acceptStaffInvitation}
      onNavigate={onNavigate}
    />
  );
}
