import { useEffect, useState, type FormEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Button, Card, Icon, Input } from "../../shared/ui";
import { acceptGuardianInvitation, previewGuardianInvitation } from "../office/api";
import { loginSession, switchSchoolContext } from "./api";

/** A parent opens the school's link, sets a password and lands in the Family Portal. */
export function ParentInvitePage({ onNavigate }: { onNavigate: (path: string) => void }) {
  const queryClient = useQueryClient();
  // The link carries the token in the fragment, which browsers never send.
  const [token, setToken] = useState(
    () => new URLSearchParams(window.location.hash.slice(1)).get("token") ?? ""
  );
  const [password, setPassword] = useState("");
  const [confirm, setConfirm] = useState("");
  const [mismatch, setMismatch] = useState(false);
  // What was submitted for checking; a link is checked at once.
  const [checking, setChecking] = useState(token.trim());

  const preview = useQuery({
    queryKey: ["parent-invite", checking],
    queryFn: () => previewGuardianInvitation(checking),
    enabled: Boolean(checking),
    retry: false,
    staleTime: Infinity,
    gcTime: 0,
  });

  useEffect(() => {
    if (window.location.hash) window.history.replaceState({}, "", window.location.pathname);
  }, []);

  const join = useMutation({
    mutationFn: async () => {
      const joined = await acceptGuardianInvitation({ token: token.trim(), password });
      try {
        const session = await loginSession({ identifier: joined.login_identifier, password });
        if (session.mfa_required && !session.mfa_verified) return "/login";
        await switchSchoolContext({ school_id: joined.school_id, context_type: "guardian" });
        return "/family";
      } catch {
        // The invite is used and the account is ready, so only signing in is left.
        return "/login";
      }
    },
    onSuccess: async (next) => {
      await queryClient.cancelQueries();
      queryClient.clear();
      onNavigate(next);
    },
  });

  const invite = preview.data;
  const failure = invite ? join.error : preview.error;
  const error = mismatch
    ? "The two passwords do not match"
    : failure
      ? failure instanceof Error
        ? failure.message
        : "Something went wrong. Try again"
      : null;

  function handleJoin(e: FormEvent) {
    e.preventDefault();
    const different = !invite?.has_account && password !== confirm;
    setMismatch(different);
    if (!different) join.mutate();
  }

  return (
    <main className="flex min-h-screen items-center justify-center bg-canvas px-4 py-12">
      <div className="w-full max-w-md">
        <div className="mb-6 text-center">
          <span className="mx-auto flex h-12 w-12 items-center justify-center rounded-[16px] bg-primary text-white">
            <Icon name="family" size={22} />
          </span>
          <h1 className="mt-4 t-page-heading">Accept parent invite</h1>
          <p className="mt-2 text-sm text-ink-secondary">
            {invite
              ? `${invite.school_name} invited ${invite.guardian_name} to the Family Portal.`
              : "Use the invite from your child's school to open the Family Portal."}
          </p>
        </div>

        <Card>
          {error ? (
            <p
              role="alert"
              className="mb-4 rounded-[var(--radius-input)] border border-status-error bg-status-error-bg px-4 py-3 text-sm text-status-error-text"
            >
              {error}
            </p>
          ) : null}
          {invite ? (
            <form onSubmit={handleJoin} className="space-y-4">
              <Input
                label="You will sign in with"
                id="parent-login"
                autoComplete="username"
                readOnly
                value={invite.login_identifier}
              />
              {invite.has_account ? (
                <p className="text-sm text-ink-secondary">
                  You already have a TaleemOS account. Enter its current password to add your child.
                </p>
              ) : null}
              <Input
                label={invite.has_account ? "Current password" : "New password (at least 8 characters)"}
                id="parent-password"
                type="password"
                autoComplete={invite.has_account ? "current-password" : "new-password"}
                required
                minLength={8}
                value={password}
                onChange={(e) => setPassword(e.target.value)}
              />
              {invite.has_account ? null : (
                <Input
                  label="Confirm password"
                  id="parent-confirm"
                  type="password"
                  autoComplete="new-password"
                  required
                  value={confirm}
                  onChange={(e) => setConfirm(e.target.value)}
                />
              )}
              <Button type="submit" className="w-full" loading={join.isPending}>
                {join.isPending ? "Opening..." : "Open Family Portal"}
              </Button>
            </form>
          ) : (
            <form
              onSubmit={(e) => {
                e.preventDefault();
                if (token.trim() === checking) void preview.refetch();
                else setChecking(token.trim());
              }}
              className="space-y-4"
            >
              <Input
                label="Invite token"
                id="parent-token"
                required
                minLength={10}
                value={token}
                onChange={(e) => setToken(e.target.value)}
              />
              <Button type="submit" className="w-full" loading={preview.isFetching}>
                {preview.isFetching ? "Checking..." : "Continue"}
              </Button>
            </form>
          )}
        </Card>
        <button
          type="button"
          onClick={() => onNavigate("/login")}
          className="mx-auto mt-5 block text-sm font-medium text-primary hover:underline"
        >
          Back to sign in
        </button>
      </div>
    </main>
  );
}
