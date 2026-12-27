import { useEffect, useState, type FormEvent } from "react";
import { useMutation } from "@tanstack/react-query";
import { Button, Card, Icon, Input } from "../../shared/ui";
import { activateSchoolOwnerAccount } from "./api";

/**
 * Step 9: the owner sets their own password.
 *
 * This is the only place an owner password is ever chosen, which is what keeps
 * it out of any platform operator's hands.
 */
export function ActivateAccountPage({
  onNavigate,
}: {
  onNavigate: (path: string) => void;
}) {
  // The link carries the token in the fragment, which browsers never send.
  const [token, setToken] = useState(
    () => new URLSearchParams(window.location.hash.slice(1)).get("token") ?? ""
  );
  const [password, setPassword] = useState("");
  const [confirm, setConfirm] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [doneLogin, setDoneLogin] = useState<string | null>(null);

  useEffect(() => {
    if (window.location.hash) {
      window.history.replaceState({}, "", window.location.pathname);
    }
  }, []);

  const activate = useMutation({
    mutationFn: () => activateSchoolOwnerAccount({ token: token.trim(), password }),
    onSuccess: (data) => {
      setDoneLogin(data.login_identifier);
      setError(null);
    },
    onError: (e: unknown) =>
      setError(e instanceof Error ? e.message : "Activation failed"),
  });

  function handleSubmit(e: FormEvent) {
    e.preventDefault();
    setError(null);
    if (password.length < 8) {
      setError("Password must be at least 8 characters");
      return;
    }
    if (password !== confirm) {
      setError("The two passwords do not match");
      return;
    }
    activate.mutate();
  }

  return (
    <div className="flex min-h-screen items-center justify-center bg-canvas px-4 py-12">
      <div className="w-full max-w-md">
        <div className="mb-6 text-center">
          <span className="mx-auto flex h-12 w-12 items-center justify-center rounded-[16px] bg-primary text-white">
            <Icon name="approvals" size={22} />
          </span>
          <h1 className="mt-4 t-page-heading">Activate your account</h1>
          <p className="mt-2 text-sm text-ink-secondary">
            Choose the password you will use to sign in. Our team cannot see it.
          </p>
        </div>

        <Card>
          {doneLogin ? (
            <div className="space-y-4 text-center">
              <h2 className="t-card-heading">Account ready</h2>
              <p className="text-sm text-ink-secondary">
                You can now sign in as <strong>{doneLogin}</strong> and finish
                setting up your school.
              </p>
              <Button className="w-full" onClick={() => onNavigate("/login?next=/setup")}>
                Go to sign in
              </Button>
            </div>
          ) : (
            <form onSubmit={handleSubmit} className="space-y-4">
              {error ? (
                <p
                  role="alert"
                  className="rounded-[var(--radius-input)] border border-status-error bg-status-error-bg px-4 py-3 text-sm text-status-error-text"
                >
                  {error}
                </p>
              ) : null}
              <Input
                label="Activation token"
                id="activation-token"
                required
                value={token}
                onChange={(e) => setToken(e.target.value)}
              />
              <Input
                label="New password"
                id="activation-password"
                type="password"
                autoComplete="new-password"
                required
                minLength={8}
                value={password}
                onChange={(e) => setPassword(e.target.value)}
              />
              <Input
                label="Confirm password"
                id="activation-confirm"
                type="password"
                autoComplete="new-password"
                required
                value={confirm}
                onChange={(e) => setConfirm(e.target.value)}
              />
              <Button type="submit" className="w-full" loading={activate.isPending}>
                {activate.isPending ? "Activating..." : "Activate account"}
              </Button>
            </form>
          )}
        </Card>
      </div>
    </div>
  );
}
