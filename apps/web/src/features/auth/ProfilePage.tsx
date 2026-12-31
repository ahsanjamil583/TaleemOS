import { useEffect, useState, type ChangeEvent, type FormEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { MfaEnrollment } from "./MfaEnrollment";
import {
  changeMyPassword,
  deleteMyAvatar,
  getMyProfile,
  listMySessions,
  revokeMyOtherSessions,
  updateMyProfile,
  uploadMyAvatar,
} from "./profileApi";

function resolveAvatarSrc(avatarUrl: string | null | undefined): string | null {
  if (!avatarUrl) return null;
  const origin = import.meta.env.VITE_API_ORIGIN ?? "";
  return `${origin}${avatarUrl}`;
}

function getInitials(name: string | null | undefined): string {
  const parts = (name ?? "").trim().split(/\s+/).filter(Boolean);
  if (parts.length === 0) return "?";
  return parts
    .slice(0, 2)
    .map((p) => p[0]?.toUpperCase() ?? "")
    .join("");
}

export function ProfilePage() {
  const queryClient = useQueryClient();
  const profileQuery = useQuery({ queryKey: ["auth", "profile"], queryFn: getMyProfile });
  const sessionsQuery = useQuery({ queryKey: ["auth", "sessions"], queryFn: listMySessions });
  const profile = profileQuery.data ?? null;

  const [fullName, setFullName] = useState("");
  const [phone, setPhone] = useState("");
  const [notice, setNotice] = useState<{ ok: boolean; text: string } | null>(null);

  // Password form state
  const [currentPassword, setCurrentPassword] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [showMfaSetup, setShowMfaSetup] = useState(false);

  useEffect(() => {
    if (profile) {
      setFullName(profile.full_name ?? "");
      setPhone(profile.phone ?? "");
    }
  }, [profile]);

  const saveMut = useMutation({
    mutationFn: () =>
      updateMyProfile({
        full_name: fullName.trim(),
        phone: phone.trim() || null,
      }),
    onSuccess: () => {
      setNotice({ ok: true, text: "Your profile has been updated." });
      void queryClient.invalidateQueries({ queryKey: ["auth", "profile"] });
      void queryClient.invalidateQueries({ queryKey: ["auth", "me"] });
    },
    onError: (err) =>
      setNotice({
        ok: false,
        text: err instanceof Error ? err.message : "Could not update profile.",
      }),
  });

  const avatarMut = useMutation({
    mutationFn: (payload: { filename: string; content_type: string; content_base64: string }) =>
      uploadMyAvatar(payload),
    onSuccess: () => {
      setNotice({ ok: true, text: "Profile photo updated." });
      void queryClient.invalidateQueries({ queryKey: ["auth", "profile"] });
    },
    onError: (err) =>
      setNotice({
        ok: false,
        text: err instanceof Error ? err.message : "Could not upload profile photo.",
      }),
  });

  const removeAvatarMut = useMutation({
    mutationFn: deleteMyAvatar,
    onSuccess: () => {
      setNotice({ ok: true, text: "Profile photo removed." });
      void queryClient.invalidateQueries({ queryKey: ["auth", "profile"] });
    },
    onError: (err) =>
      setNotice({
        ok: false,
        text: err instanceof Error ? err.message : "Could not remove profile photo.",
      }),
  });

  const passwordMut = useMutation({
    mutationFn: () =>
      changeMyPassword({
        current_password: currentPassword,
        new_password: newPassword,
      }),
    onSuccess: (res) => {
      setCurrentPassword("");
      setNewPassword("");
      setConfirmPassword("");
      setNotice({
        ok: true,
        text:
          res.other_sessions_revoked > 0
            ? `Password updated. Signed out ${res.other_sessions_revoked} other device(s).`
            : "Password updated successfully.",
      });
      void queryClient.invalidateQueries({ queryKey: ["auth", "sessions"] });
    },
    onError: (err) =>
      setNotice({
        ok: false,
        text: err instanceof Error ? err.message : "Could not change password.",
      }),
  });

  const revokeOthersMut = useMutation({
    mutationFn: revokeMyOtherSessions,
    onSuccess: (res) => {
      setNotice({
        ok: true,
        text:
          res.revoked_count > 0
            ? `Signed out ${res.revoked_count} other active session(s).`
            : "No other active sessions were found.",
      });
      void queryClient.invalidateQueries({ queryKey: ["auth", "sessions"] });
    },
    onError: (err) =>
      setNotice({
        ok: false,
        text: err instanceof Error ? err.message : "Could not sign out other devices.",
      }),
  });

  function handleAvatarPick(e: ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0];
    if (!file) return;
    if (!["image/png", "image/jpeg"].includes(file.type)) {
      setNotice({ ok: false, text: "Please select a PNG or JPEG image." });
      e.target.value = "";
      return;
    }
    if (file.size > 2 * 1024 * 1024) {
      setNotice({ ok: false, text: "Profile photo must be 2 MB or smaller." });
      e.target.value = "";
      return;
    }
    const reader = new FileReader();
    reader.onload = () => {
      const result = String(reader.result ?? "");
      const base64 = result.includes(",") ? result.split(",")[1] : result;
      avatarMut.mutate({
        filename: file.name,
        content_type: file.type,
        content_base64: base64,
      });
    };
    reader.readAsDataURL(file);
    e.target.value = "";
  }

  function handleProfileSubmit(e: FormEvent) {
    e.preventDefault();
    setNotice(null);
    saveMut.mutate();
  }

  function handlePasswordSubmit(e: FormEvent) {
    e.preventDefault();
    setNotice(null);
    if (newPassword.length < 8) {
      setNotice({ ok: false, text: "New password must be at least 8 characters long." });
      return;
    }
    if (newPassword !== confirmPassword) {
      setNotice({ ok: false, text: "New password and confirmation do not match." });
      return;
    }
    passwordMut.mutate();
  }

  const avatarSrc = resolveAvatarSrc(profile?.avatar_url);
  const sessions = sessionsQuery.data ?? [];
  const otherSessionsCount = sessions.filter((s) => !s.is_current).length;

  return (
    <main className="mx-auto max-w-3xl space-y-5 px-4 py-6 sm:py-8">
      <header
        className="flex flex-wrap items-center gap-4 rounded-[var(--radius-card)] p-6 text-white shadow-card-md"
        style={{ background: "var(--featured-gradient)" }}
      >
        <div className="flex h-20 w-20 shrink-0 items-center justify-center overflow-hidden rounded-full bg-white/20 text-2xl font-bold ring-2 ring-white/40">
          {avatarSrc ? (
            <img src={avatarSrc} alt={profile?.full_name ?? "Profile"} className="h-full w-full object-cover" />
          ) : (
            <span>{getInitials(profile?.full_name)}</span>
          )}
        </div>
        <div className="min-w-0 space-y-1">
          <h1 className="truncate text-2xl font-bold">{profile?.full_name ?? "My Profile"}</h1>
          <p className="truncate text-sm text-white/90">{profile?.email ?? profile?.phone ?? ""}</p>
          <div className="flex flex-wrap gap-2 pt-1 text-[11px] font-semibold">
            {profile?.email_verified ? (
              <span className="rounded-full bg-white/20 px-2.5 py-0.5">Email Verified</span>
            ) : null}
            {profile?.phone_verified ? (
              <span className="rounded-full bg-white/20 px-2.5 py-0.5">Phone Verified</span>
            ) : null}
            <span className="rounded-full bg-white/20 px-2.5 py-0.5">
              {profile?.mfa_enabled ? "2FA Enabled" : "2FA Off"}
            </span>
          </div>
        </div>
      </header>

      {notice ? (
        <div
          role={notice.ok ? "status" : "alert"}
          className={`rounded-[var(--radius-button)] border px-4 py-2.5 text-sm ${
            notice.ok
              ? "border-light-sage bg-[var(--success-bg)] text-[var(--success-text)]"
              : "border-status-error bg-[var(--error-bg)] text-[var(--error-text)]"
          }`}
        >
          {notice.text}
        </div>
      ) : null}

      {profileQuery.isLoading ? (
        <div className="rounded-[var(--radius-card)] border border-edge bg-white p-6 text-sm text-ink-secondary">
          Loading profile...
        </div>
      ) : profileQuery.isError ? (
        <div role="alert" className="rounded-[var(--radius-card)] border border-status-error bg-[var(--error-bg)] p-4 text-sm text-[var(--error-text)]">
          Could not load your profile. Please refresh and try again.
        </div>
      ) : (
        <>
          {/* Profile Photo */}
          <section className="space-y-3 rounded-[var(--radius-card)] border border-edge bg-white p-5 shadow-sm">
            <div>
              <h2 className="text-base font-semibold text-ink">Profile Photo</h2>
              <p className="text-xs text-ink-secondary">PNG or JPEG image, up to 2 MB.</p>
            </div>
            <div className="flex flex-wrap items-center gap-3">
              <label className="cursor-pointer rounded-[var(--radius-button)] bg-primary px-4 py-2 text-xs font-semibold text-white hover:opacity-95">
                {avatarMut.isPending
                  ? "Uploading..."
                  : profile?.has_avatar
                    ? "Change Photo"
                    : "Upload Photo"}
                <input
                  type="file"
                  accept="image/png,image/jpeg"
                  disabled={avatarMut.isPending}
                  onChange={handleAvatarPick}
                  className="hidden"
                />
              </label>
              {profile?.has_avatar ? (
                <button
                  type="button"
                  disabled={removeAvatarMut.isPending}
                  onClick={() => removeAvatarMut.mutate()}
                  className="rounded-[var(--radius-button)] border border-status-error bg-white px-3.5 py-2 text-xs font-semibold text-status-error-text disabled:opacity-50"
                >
                  {removeAvatarMut.isPending ? "Removing..." : "Remove Photo"}
                </button>
              ) : null}
            </div>
          </section>

          {/* Profile Details */}
          <section className="rounded-[var(--radius-card)] border border-edge bg-white p-5 shadow-sm">
            <h2 className="text-base font-semibold text-ink">Personal Information</h2>
            <form onSubmit={handleProfileSubmit} className="mt-4 space-y-4">
              <label className="block space-y-1 text-xs">
                <span className="font-medium text-ink-secondary">Full Name</span>
                <input
                  type="text"
                  required
                  minLength={2}
                  maxLength={200}
                  value={fullName}
                  onChange={(e) => setFullName(e.target.value)}
                  className="w-full rounded-[var(--radius-input)] border border-edge px-3 py-2 text-sm text-ink focus:border-primary focus:outline-none focus:ring-2 focus:ring-primary/15"
                />
              </label>
              <label className="block space-y-1 text-xs">
                <span className="font-medium text-ink-secondary">Email Address (read-only)</span>
                <input
                  type="email"
                  disabled
                  value={profile?.email ?? ""}
                  placeholder="No email linked"
                  className="w-full rounded-[var(--radius-input)] border border-edge bg-surface-secondary px-3 py-2 text-sm text-ink-secondary"
                />
              </label>
              <label className="block space-y-1 text-xs">
                <span className="font-medium text-ink-secondary">Phone Number</span>
                <input
                  type="tel"
                  maxLength={32}
                  value={phone}
                  onChange={(e) => setPhone(e.target.value)}
                  placeholder="+92 300 1234567"
                  className="w-full rounded-[var(--radius-input)] border border-edge px-3 py-2 text-sm text-ink focus:border-primary focus:outline-none focus:ring-2 focus:ring-primary/15"
                />
              </label>
              <div className="flex justify-end pt-1">
                <button
                  type="submit"
                  disabled={saveMut.isPending || fullName.trim().length < 2}
                  className="rounded-[var(--radius-button)] bg-primary px-5 py-2 text-xs font-semibold text-white disabled:opacity-50"
                >
                  {saveMut.isPending ? "Saving..." : "Save Changes"}
                </button>
              </div>
            </form>
          </section>

          {/* Change Password */}
          <section className="rounded-[var(--radius-card)] border border-edge bg-white p-5 shadow-sm">
            <h2 className="text-base font-semibold text-ink">Change Password</h2>
            <p className="mt-1 text-xs text-ink-secondary">
              Changing your password will also sign out all other active devices.
            </p>
            <form onSubmit={handlePasswordSubmit} className="mt-4 space-y-3">
              <label className="block space-y-1 text-xs">
                <span className="font-medium text-ink-secondary">Current Password</span>
                <input
                  type="password"
                  required
                  value={currentPassword}
                  onChange={(e) => setCurrentPassword(e.target.value)}
                  className="w-full rounded-[var(--radius-input)] border border-edge px-3 py-2 text-sm text-ink focus:border-primary focus:outline-none focus:ring-2 focus:ring-primary/15"
                />
              </label>
              <div className="grid gap-3 sm:grid-cols-2">
                <label className="block space-y-1 text-xs">
                  <span className="font-medium text-ink-secondary">New Password (min. 8 chars)</span>
                  <input
                    type="password"
                    required
                    minLength={8}
                    value={newPassword}
                    onChange={(e) => setNewPassword(e.target.value)}
                    className="w-full rounded-[var(--radius-input)] border border-edge px-3 py-2 text-sm text-ink focus:border-primary focus:outline-none focus:ring-2 focus:ring-primary/15"
                  />
                </label>
                <label className="block space-y-1 text-xs">
                  <span className="font-medium text-ink-secondary">Confirm New Password</span>
                  <input
                    type="password"
                    required
                    minLength={8}
                    value={confirmPassword}
                    onChange={(e) => setConfirmPassword(e.target.value)}
                    className="w-full rounded-[var(--radius-input)] border border-edge px-3 py-2 text-sm text-ink focus:border-primary focus:outline-none focus:ring-2 focus:ring-primary/15"
                  />
                </label>
              </div>
              <div className="flex justify-end pt-1">
                <button
                  type="submit"
                  disabled={passwordMut.isPending || !currentPassword || !newPassword || !confirmPassword}
                  className="rounded-[var(--radius-button)] bg-primary px-5 py-2 text-xs font-semibold text-white disabled:opacity-50"
                >
                  {passwordMut.isPending ? "Updating..." : "Update Password"}
                </button>
              </div>
            </form>
          </section>

          {/* Two-Factor Authentication */}
          <section className="space-y-3 rounded-[var(--radius-card)] border border-edge bg-white p-5 shadow-sm">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <h2 className="text-base font-semibold text-ink">Two-Factor Authentication (2FA)</h2>
                <p className="text-xs text-ink-secondary">
                  {profile?.mfa_enabled
                    ? "Two-factor sign-in is enabled on your account."
                    : "Protect your account with an authenticator app code."}
                </p>
              </div>
              {!profile?.mfa_enabled && !showMfaSetup ? (
                <button
                  type="button"
                  onClick={() => setShowMfaSetup(true)}
                  className="rounded-[var(--radius-button)] border border-primary bg-white px-3.5 py-1.5 text-xs font-semibold text-primary"
                >
                  Enable 2FA
                </button>
              ) : null}
            </div>
            {showMfaSetup && !profile?.mfa_enabled ? (
              <div className="border-t border-edge pt-2">
                <MfaEnrollment
                  onVerified={() => {
                    setShowMfaSetup(false);
                    setNotice({ ok: true, text: "Two-factor authentication enabled." });
                    void queryClient.invalidateQueries({ queryKey: ["auth", "profile"] });
                  }}
                />
              </div>
            ) : null}
          </section>

          {/* Active Sessions */}
          <section className="space-y-3 rounded-[var(--radius-card)] border border-edge bg-white p-5 shadow-sm">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <h2 className="text-base font-semibold text-ink">Active Sessions</h2>
                <p className="text-xs text-ink-secondary">
                  {sessions.length} active session(s) on your account.
                </p>
              </div>
              {otherSessionsCount > 0 ? (
                <button
                  type="button"
                  disabled={revokeOthersMut.isPending}
                  onClick={() => revokeOthersMut.mutate()}
                  className="rounded-[var(--radius-button)] border border-status-error bg-white px-3.5 py-1.5 text-xs font-semibold text-status-error-text disabled:opacity-50"
                >
                  {revokeOthersMut.isPending ? "Signing out..." : `Sign Out Other Devices (${otherSessionsCount})`}
                </button>
              ) : null}
            </div>
            <ul className="space-y-2 text-xs">
              {sessions.map((s) => (
                <li
                  key={s.id}
                  className="flex flex-wrap items-center justify-between gap-2 rounded bg-surface-secondary px-3 py-2"
                >
                  <div>
                    <strong className="text-ink">
                      {s.is_current ? "Current Session" : "Other Device"}
                    </strong>{" "}
                    <span className="text-ink-secondary">
                      • {s.active_context_type ?? s.audience}
                    </span>
                  </div>
                  <span className="text-ink-muted">
                    Expires: {new Date(s.expires_at).toLocaleString()}
                  </span>
                </li>
              ))}
            </ul>
          </section>
        </>
      )}
    </main>
  );
}
