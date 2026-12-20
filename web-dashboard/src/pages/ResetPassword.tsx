import { useEffect, useState, type FormEvent } from "react";
import { Link, useSearchParams } from "react-router-dom";
import {
  AlertCircle,
  CheckCircle2,
  Eye,
  EyeOff,
  House,
  Leaf,
  LoaderCircle,
  ShieldCheck,
} from "lucide-react";
import { useApp } from "../hooks/useApp";
import {
  applyFirebaseActionCode,
  checkFirebaseActionCodeEmail,
  confirmFirebasePasswordReset,
  isFirebaseConfigured,
  verifyFirebasePasswordResetCode,
} from "../services/firebase";
import "./management.css";

type AuthActionMode = "resetPassword" | "verifyEmail" | "recoverEmail";

function friendlyActionError(err: unknown): string {
  const msg = err instanceof Error ? err.message : "";
  if (
    msg.includes("auth/expired-action-code") ||
    msg.includes("auth/invalid-action-code")
  ) {
    return "This link has expired or has already been used. Please request a new one.";
  }
  if (msg.includes("auth/weak-password")) {
    return "Please choose a stronger password (at least 8 characters).";
  }
  if (msg.includes("auth/user-disabled") || msg.includes("auth/user-not-found")) {
    return "This account could not be found or is no longer active.";
  }
  if (msg.includes("auth/too-many-requests")) {
    return "Too many attempts. Please wait a moment and try again.";
  }
  return "Could not complete this request right now. Please try again.";
}

export default function ResetPassword() {
  const { notify } = useApp();
  const [searchParams] = useSearchParams();
  const oobCode = searchParams.get("oobCode")?.trim() ?? "";
  const rawMode = searchParams.get("mode")?.trim() ?? "resetPassword";
  const mode: AuthActionMode =
    rawMode === "verifyEmail" || rawMode === "recoverEmail"
      ? rawMode
      : "resetPassword";

  const canVerify = Boolean(oobCode) && isFirebaseConfigured;
  const [verifying, setVerifying] = useState(canVerify);
  const [accountEmail, setAccountEmail] = useState("");
  const [codeError, setCodeError] = useState(
    !oobCode
      ? "Missing verification link. Request a fresh link from your OxyNest account."
      : !isFirebaseConfigured
        ? "Account actions are temporarily unavailable."
        : "",
  );
  const [password, setPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [completed, setCompleted] = useState(false);

  const hasMinLength = password.length >= 8;
  const passwordsMatch = password.length > 0 && password === confirmPassword;

  useEffect(() => {
    if (!canVerify) return;
    let active = true;

    const run = async () => {
      if (mode === "verifyEmail") {
        await applyFirebaseActionCode(oobCode);
        if (!active) return;
        setCompleted(true);
        notify("Your OxyNest email address is verified.");
      } else if (mode === "recoverEmail") {
        const restored = await checkFirebaseActionCodeEmail(oobCode).catch(
          () => "",
        );
        await applyFirebaseActionCode(oobCode);
        if (!active) return;
        setAccountEmail(restored);
        setCompleted(true);
        notify("Your OxyNest email address has been restored.");
      } else {
        const email = await verifyFirebasePasswordResetCode(oobCode);
        if (!active) return;
        setAccountEmail(email);
        setCodeError("");
      }
    };

    run()
      .catch((err) => {
        if (!active) return;
        setCodeError(friendlyActionError(err));
      })
      .finally(() => {
        if (active) setVerifying(false);
      });

    return () => {
      active = false;
    };
  }, [canVerify, mode, notify, oobCode]);

  async function submit(event: FormEvent) {
    event.preventDefault();
    setError("");
    if (!hasMinLength) {
      setError("Please choose a password with at least 8 characters.");
      return;
    }
    if (!passwordsMatch) {
      setError("Passwords do not match. Please check and try again.");
      return;
    }
    setBusy(true);
    try {
      await confirmFirebasePasswordReset(oobCode, password);
      setPassword("");
      setConfirmPassword("");
      setCompleted(true);
      notify("Your OxyNest password has been updated.");
    } catch (err) {
      setError(friendlyActionError(err));
    } finally {
      setBusy(false);
    }
  }

  const heading = completed
    ? mode === "verifyEmail"
      ? "Email verified."
      : mode === "recoverEmail"
        ? "Email restored."
        : "Password updated."
    : codeError
      ? "Link expired."
      : mode === "verifyEmail"
        ? "Verifying email."
        : mode === "recoverEmail"
          ? "Restoring email."
          : "Set a new password.";

  const subtitle = completed
    ? mode === "verifyEmail"
      ? "Your email address has been confirmed. You can now sign in to OxyNest."
      : mode === "recoverEmail"
        ? `Your account email${accountEmail ? ` (${accountEmail})` : ""} has been restored.`
        : "You can now sign in to your OxyNest dashboard with your new password."
    : accountEmail
      ? `Choose a new password for ${accountEmail}.`
      : mode === "verifyEmail"
        ? "Confirming your OxyNest email address."
        : "Verify your link to continue.";

  return (
    <div className="manage-auth">
      <section className="manage-auth-story">
        <Link to="/" className="manage-auth-brand">
          <Leaf size={32} strokeWidth={1.5} />
          OxyNest
          <span
            style={{
              fontSize: 12,
              letterSpacing: 2,
              marginLeft: 9,
              opacity: 0.6,
            }}
          >
            AIR, CONSIDERED.
          </span>
        </Link>
        <div>
          <h2>
            A fresh start
            <br />
            for your account.
          </h2>
          <p>
            Thoughtful security for your OxyNest purifiers and live air quality
            dashboard.
          </p>
        </div>
        <small>Designed around the air you live in.</small>
      </section>

      <main className="manage-auth-panel">
        <div className="manage-auth-inner">
          <span className="badge green">OxyNest account</span>
          <h1>{heading}</h1>
          <p className="muted">{subtitle}</p>

          {verifying ? (
            <div className="manage-confirm" role="status">
              <LoaderCircle size={28} className="spin" />
              <h3>Verifying your link</h3>
              <p>Please wait a moment while we confirm your request.</p>
            </div>
          ) : completed ? (
            <div className="manage-confirm" role="status">
              <CheckCircle2 size={30} color="#34714a" />
              <h3>All set</h3>
              <p>
                {mode === "verifyEmail"
                  ? "Your email is verified and your OxyNest account is ready."
                  : mode === "recoverEmail"
                    ? "Your original email address is active again."
                    : "Your OxyNest password has been changed. Sign in to reconnect with your purifiers."}
              </p>
              <Link className="button primary" to="/login">
                Sign in to OxyNest
              </Link>
            </div>
          ) : codeError ? (
            <div className="manage-confirm" role="alert">
              <AlertCircle size={30} color="#b45309" />
              <h3>Link unavailable</h3>
              <p>{codeError}</p>
              <Link
                className="button primary"
                to={mode === "resetPassword" ? "/forgot-password" : "/login"}
              >
                {mode === "resetPassword"
                  ? "Request a new reset link"
                  : "Back to sign in"}
              </Link>
            </div>
          ) : (
            <form className="manage-form" onSubmit={submit}>
              <label>
                New password
                <div style={{ position: "relative" }}>
                  <input
                    name="new-password"
                    type={showPassword ? "text" : "password"}
                    value={password}
                    required
                    minLength={8}
                    autoComplete="new-password"
                    onChange={(event) => setPassword(event.target.value)}
                    placeholder="At least 8 characters"
                    style={{ width: "100%", paddingRight: 42 }}
                  />
                  <button
                    type="button"
                    aria-label={
                      showPassword ? "Hide password" : "Show password"
                    }
                    onClick={() => setShowPassword((prev) => !prev)}
                    style={{
                      position: "absolute",
                      right: 10,
                      top: "50%",
                      transform: "translateY(-50%)",
                      background: "transparent",
                      border: 0,
                      padding: 4,
                      cursor: "pointer",
                      color: "inherit",
                      opacity: 0.7,
                    }}
                  >
                    {showPassword ? <EyeOff size={18} /> : <Eye size={18} />}
                  </button>
                </div>
              </label>

              <label>
                Confirm new password
                <input
                  name="confirm-password"
                  type={showPassword ? "text" : "password"}
                  value={confirmPassword}
                  required
                  minLength={8}
                  autoComplete="new-password"
                  onChange={(event) => setConfirmPassword(event.target.value)}
                  placeholder="Re-enter your new password"
                />
              </label>

              <div
                style={{
                  display: "flex",
                  flexDirection: "column",
                  gap: 6,
                  fontSize: 13,
                  marginTop: -4,
                }}
              >
                <span
                  style={{
                    display: "inline-flex",
                    alignItems: "center",
                    gap: 6,
                    color: hasMinLength ? "#34714a" : "var(--muted)",
                  }}
                >
                  <CheckCircle2 size={14} />
                  At least 8 characters
                </span>
                <span
                  style={{
                    display: "inline-flex",
                    alignItems: "center",
                    gap: 6,
                    color: passwordsMatch ? "#34714a" : "var(--muted)",
                  }}
                >
                  <CheckCircle2 size={14} />
                  Passwords match
                </span>
              </div>

              {error && (
                <p role="alert" className="manage-error">
                  {error}
                </p>
              )}

              <button
                className="button primary"
                type="submit"
                disabled={busy || !hasMinLength || !passwordsMatch}
              >
                {busy ? "Updating password..." : "Update password"}
              </button>
            </form>
          )}

          <div className="manage-auth-links">
            <Link to="/login">Back to sign in</Link>
            <Link to="/">
              <House size={14} />
              Back to dashboard
            </Link>
          </div>
          <div className="manage-auth-trust">
            <ShieldCheck size={16} />
            <span>Protected with Firebase Authentication</span>
          </div>
        </div>
      </main>
    </div>
  );
}
