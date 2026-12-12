import React, { useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { AlertCircle, ArrowLeft, Eye, EyeOff, Lock, ShieldCheck, UserPlus } from "lucide-react";
import { z } from "zod";
import { ApiError } from "../api/client";
import { BrandLogo } from "../components/BrandLogo";
import { useAuth } from "../context/AuthContext";
import type { UserRole } from "../types/api";

const registerSchema = z.object({
  username: z
    .string()
    .trim()
    .min(3, "Username must be at least 3 characters.")
    .regex(/^[a-zA-Z0-9_.-]+$/, "Username may only contain letters, numbers, _, ., and -."),
  full_name: z.string().trim().min(2, "Full name is required."),
  email: z
    .string()
    .trim()
    .optional()
    .refine((v) => !v || /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(v), "Enter a valid email address."),
  password: z.string().min(8, "Password must be at least 8 characters."),
  role: z.enum(["investigator", "analyst", "viewer"]),
});

export const LoginPage: React.FC = () => {
  const { login, register, isAuthenticated } = useAuth();
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();
  const redirectPath = searchParams.get("redirect") || "/workspace/overview";

  const [mode, setMode] = useState<"login" | "register">("login");
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [fullName, setFullName] = useState("");
  const [email, setEmail] = useState("");
  const [role, setRole] = useState<Exclude<UserRole, "admin">>("investigator");
  const [invitationToken, setInvitationToken] = useState(searchParams.get("invite") || "");
  const [showPassword, setShowPassword] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  React.useEffect(() => {
    if (isAuthenticated) {
      navigate(redirectPath, { replace: true });
    }
  }, [isAuthenticated, navigate, redirectPath]);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setNotice(null);

    if (mode === "login") {
      if (!username.trim() || !password) {
        setError("Enter both username and password.");
        return;
      }
      setSubmitting(true);
      try {
        await login(username.trim(), password);
        navigate(redirectPath, { replace: true });
      } catch (err) {
        if (err instanceof ApiError) {
          setError(err.message);
        } else {
          setError("Unable to reach authentication service.");
        }
      } finally {
        setSubmitting(false);
      }
      return;
    }

    const parsed = registerSchema.safeParse({
      username,
      full_name: fullName,
      email: email.trim() || undefined,
      password,
      role,
    });
    if (!parsed.success) {
      setError(parsed.error.issues[0]?.message || "Check registration fields.");
      return;
    }

    setSubmitting(true);
    try {
      const created = await register({
        ...parsed.data,
        invitation_token: invitationToken.trim() || undefined,
      });
      if (created.approval_status === "pending") {
        setNotice(
          "Registration received. Investigator accounts require Administrator approval or an invitation token before signing in."
        );
        setMode("login");
        setPassword("");
      } else {
        await login(parsed.data.username, parsed.data.password);
        navigate(redirectPath, { replace: true });
      }
    } catch (err) {
      if (err instanceof ApiError) {
        setError(err.message);
      } else {
        setError("Registration failed. Verify backend availability.");
      }
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div
      style={{
        minHeight: "100vh",
        backgroundColor: "#080808",
        display: "grid",
        gridTemplateRows: "auto 1fr",
      }}
    >
      <header
        style={{
          display: "flex",
          alignItems: "center",
          justifyContent: "space-between",
          padding: "1.25rem 2.5rem",
          borderBottom: "1px solid #1C1C1C",
        }}
      >
        <Link to="/" style={{ textDecoration: "none" }}>
          <BrandLogo size={32} />
        </Link>
        <Link to="/" className="btn btn-secondary" style={{ fontSize: "0.78rem", padding: "0.5rem 0.9rem" }}>
          <ArrowLeft size={14} /> Return to Overview
        </Link>
      </header>

      <main
        style={{
          display: "grid",
          placeItems: "center",
          padding: "2rem 1.25rem",
        }}
      >
        <div
          style={{
            width: "100%",
            maxWidth: "460px",
            backgroundColor: "#0D0D0D",
            border: "1px solid #2A2A2A",
            borderRadius: "4px",
            padding: "2.25rem",
          }}
        >
          <div style={{ display: "flex", alignItems: "center", gap: "0.5rem", marginBottom: "0.75rem" }}>
            <span style={{ width: "20px", height: "1px", backgroundColor: "#D90416" }} />
            <span
              style={{
                fontSize: "0.68rem",
                letterSpacing: "0.18em",
                textTransform: "uppercase",
                color: "#A0A0A0",
              }}
            >
              AUTHORIZED WORKSPACE ACCESS
            </span>
          </div>

          <h1
            className="font-serif"
            style={{
              fontSize: "1.65rem",
              fontWeight: 700,
              color: "#FFFFFF",
              marginBottom: "0.5rem",
            }}
          >
            {mode === "login" ? "Sign In to Investigation" : "Create Investigator Account"}
          </h1>
          <p style={{ fontSize: "0.86rem", color: "#A0A0A0", marginBottom: "1.5rem", lineHeight: 1.55 }}>
            {mode === "login"
              ? "Authenticate with your workspace credentials to access case records and evidence analysis."
              : "Register an investigator, analyst, or viewer account. Administrative roles cannot be self-assigned."}
          </p>

          <div
            style={{
              display: "grid",
              gridTemplateColumns: "1fr 1fr",
              gap: "0.4rem",
              padding: "0.25rem",
              backgroundColor: "#171717",
              borderRadius: "3px",
              marginBottom: "1.4rem",
            }}
          >
            <button
              type="button"
              onClick={() => {
                setMode("login");
                setError(null);
              }}
              style={{
                padding: "0.55rem",
                borderRadius: "2px",
                border: "none",
                backgroundColor: mode === "login" ? "#242424" : "transparent",
                color: mode === "login" ? "#FFFFFF" : "#A0A0A0",
                fontWeight: 600,
                fontSize: "0.82rem",
                cursor: "pointer",
              }}
            >
              Sign In
            </button>
            <button
              type="button"
              onClick={() => {
                setMode("register");
                setError(null);
              }}
              style={{
                padding: "0.55rem",
                borderRadius: "2px",
                border: "none",
                backgroundColor: mode === "register" ? "#242424" : "transparent",
                color: mode === "register" ? "#FFFFFF" : "#A0A0A0",
                fontWeight: 600,
                fontSize: "0.82rem",
                cursor: "pointer",
              }}
            >
              Register
            </button>
          </div>

          {error && (
            <div
              role="alert"
              style={{
                display: "flex",
                alignItems: "flex-start",
                gap: "0.6rem",
                padding: "0.75rem 0.9rem",
                marginBottom: "1.15rem",
                backgroundColor: "rgba(217, 4, 22, 0.12)",
                border: "1px solid rgba(217, 4, 22, 0.45)",
                borderRadius: "3px",
                color: "#FCA5A5",
                fontSize: "0.84rem",
              }}
            >
              <AlertCircle size={16} style={{ flexShrink: 0, marginTop: "2px" }} />
              <span>{error}</span>
            </div>
          )}

          {notice && (
            <div
              style={{
                padding: "0.75rem 0.9rem",
                marginBottom: "1.15rem",
                backgroundColor: "#171717",
                border: "1px solid #333333",
                borderRadius: "3px",
                color: "#E8E8E8",
                fontSize: "0.84rem",
              }}
            >
              {notice}
            </div>
          )}

          <form onSubmit={handleSubmit} style={{ display: "flex", flexDirection: "column", gap: "1rem" }}>
            <div>
              <label htmlFor="auth-username" className="field-label">
                Username
              </label>
              <input
                id="auth-username"
                className="input"
                type="text"
                autoComplete="username"
                value={username}
                onChange={(e) => setUsername(e.target.value)}
                placeholder="e.g. jane_lead"
                required
              />
            </div>

            {mode === "register" && (
              <>
                <div>
                  <label htmlFor="auth-fullname" className="field-label">
                    Full Name
                  </label>
                  <input
                    id="auth-fullname"
                    className="input"
                    type="text"
                    value={fullName}
                    onChange={(e) => setFullName(e.target.value)}
                    placeholder="Investigator full name"
                    required
                  />
                </div>
                <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: "0.75rem" }}>
                  <div>
                    <label htmlFor="auth-email" className="field-label">
                      Email (Optional)
                    </label>
                    <input
                      id="auth-email"
                      className="input"
                      type="email"
                      value={email}
                      onChange={(e) => setEmail(e.target.value)}
                      placeholder="name@agency.local"
                    />
                  </div>
                  <div>
                    <label htmlFor="auth-role" className="field-label">
                      Workspace Role
                    </label>
                    <select
                      id="auth-role"
                      className="select"
                      value={role}
                      onChange={(e) => setRole(e.target.value as Exclude<UserRole, "admin">)}
                    >
                      <option value="investigator">Investigator (Requires Approval/Invite)</option>
                      <option value="analyst">Analyst</option>
                      <option value="viewer">Viewer</option>
                    </select>
                  </div>
                </div>
                {role === "investigator" && (
                  <div>
                    <label htmlFor="auth-invite" className="field-label">
                      Invitation Token (Optional — Required for Instant Approval)
                    </label>
                    <input
                      id="auth-invite"
                      className="input"
                      type="text"
                      value={invitationToken}
                      onChange={(e) => setInvitationToken(e.target.value)}
                      placeholder="inv_... (leave blank to submit pending approval)"
                    />
                  </div>
                )}
              </>
            )}

            <div>
              <label htmlFor="auth-password" className="field-label">
                Password
              </label>
              <div style={{ position: "relative" }}>
                <input
                  id="auth-password"
                  className="input"
                  type={showPassword ? "text" : "password"}
                  autoComplete={mode === "login" ? "current-password" : "new-password"}
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  placeholder={mode === "login" ? "Enter password" : "Minimum 8 characters"}
                  style={{ paddingRight: "2.6rem" }}
                  required
                />
                <button
                  type="button"
                  aria-label={showPassword ? "Hide password" : "Show password"}
                  onClick={() => setShowPassword((prev) => !prev)}
                  style={{
                    position: "absolute",
                    right: "0.55rem",
                    top: "50%",
                    transform: "translateY(-50%)",
                    background: "transparent",
                    border: "none",
                    color: "#A0A0A0",
                    cursor: "pointer",
                    display: "inline-flex",
                    padding: "0.25rem",
                  }}
                >
                  {showPassword ? <EyeOff size={16} /> : <Eye size={16} />}
                </button>
              </div>
            </div>

            <button
              type="submit"
              className="btn btn-primary"
              disabled={submitting}
              style={{ width: "100%", padding: "0.78rem 1rem", marginTop: "0.35rem" }}
            >
              {mode === "login" ? <Lock size={15} /> : <UserPlus size={15} />}
              {submitting
                ? mode === "login"
                  ? "Authenticating..."
                  : "Creating Account..."
                : mode === "login"
                ? "Enter Investigation Workspace"
                : "Register & Enter Workspace"}
            </button>
          </form>

          <div
            style={{
              marginTop: "1.4rem",
              paddingTop: "1rem",
              borderTop: "1px solid #1E1E1E",
              display: "flex",
              alignItems: "flex-start",
              gap: "0.55rem",
              fontSize: "0.75rem",
              color: "#777777",
              lineHeight: 1.5,
            }}
          >
            <ShieldCheck size={15} color="#A0A0A0" style={{ flexShrink: 0, marginTop: "1px" }} />
            <span>
              Passwords are never stored in browser storage. Sessions use short-lived bearer tokens stored in session
              memory only.
            </span>
          </div>
        </div>
      </main>
    </div>
  );
};
