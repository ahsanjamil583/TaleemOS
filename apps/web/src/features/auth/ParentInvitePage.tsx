import { acceptGuardianInvitation, previewGuardianInvitation } from "../office/api";
import { AcceptInvite } from "./AcceptInvite";

export function ParentInvitePage({ onNavigate }: { onNavigate: (path: string) => void }) {
  return (
    <AcceptInvite
      kind="parent"
      icon="family"
      title="Accept parent invite"
      intro={(i) => `${i.school_name} invited ${i.guardian_name} to the Family Portal.`}
      help="Use the invite from your child's school to open the Family Portal."
      existingAccountHelp="You already have a TaleemOS account. Enter its current password to add your child."
      submitLabel="Open Family Portal"
      home="/family"
      contextType="guardian"
      preview={previewGuardianInvitation}
      accept={acceptGuardianInvitation}
      onNavigate={onNavigate}
    />
  );
}
