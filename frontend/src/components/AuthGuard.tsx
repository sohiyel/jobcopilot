import { useState } from "react";
import { useAuth } from "../lib/useAuth";
import "./AuthGuard.css";

export function AuthGuard({ children }: { children: React.ReactNode }) {
  const { user, loading, signIn, signUp } = useAuth();
  const [isSignUp, setIsSignUp] = useState(false);
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | null>(null);
  const [isSubmitting, setIsSubmitting] = useState(false);

  if (loading) {
    return (
      <div className="auth-loading">
        <div className="auth-loading__spinner" />
        <p>Loading...</p>
      </div>
    );
  }

  if (!user) {
    const handleSubmit = async (e: React.FormEvent) => {
      e.preventDefault();
      setError(null);
      setSuccess(null);
      setIsSubmitting(true);

      try {
        if (isSignUp) {
          const { data, error } = await signUp(email, password);

          if (error) {
            setError(error.message);
          } else if (data?.user && !data.session) {
            // Email confirmation required
            setSuccess(
              "Account created! Please check your email to confirm your account before signing in."
            );
            setIsSignUp(false);
            setPassword("");
          }
        } else {
          const { error } = await signIn(email, password);

          if (error) {
            setError(error.message);
          }
        }
      } catch (err) {
        setError(err instanceof Error ? err.message : "An error occurred");
      } finally {
        setIsSubmitting(false);
      }
    };

    return (
      <div className="auth-container">
        <div className="auth-card">
          <h1 className="auth-title">JobCopilot</h1>
          <p className="auth-subtitle">
            {isSignUp ? "Create your account" : "Sign in to your account"}
          </p>

          <form onSubmit={handleSubmit} className="auth-form" aria-label={isSignUp ? "Sign up form" : "Sign in form"}>
            <div className="auth-form__field">
              <label htmlFor="email">Email</label>
              <input
                id="email"
                type="email"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="you@example.com"
                required
                disabled={isSubmitting}
                aria-required="true"
                aria-invalid={error ? "true" : "false"}
                aria-describedby={error ? "auth-error" : undefined}
              />
            </div>

            <div className="auth-form__field">
              <label htmlFor="password">Password</label>
              <input
                id="password"
                type="password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="••••••••"
                required
                disabled={isSubmitting}
                minLength={8}
                aria-required="true"
                aria-invalid={error ? "true" : "false"}
                aria-describedby={error ? "auth-error" : "password-hint"}
              />
              <span id="password-hint" className="auth-hint">Minimum 8 characters</span>
            </div>

            {error && <div id="auth-error" className="auth-error" role="alert" aria-live="polite">{error}</div>}
            {success && <div className="auth-success" role="status" aria-live="polite">{success}</div>}

            <button
              type="submit"
              className="auth-submit"
              disabled={isSubmitting}
              aria-busy={isSubmitting}
            >
              {isSubmitting
                ? "Processing..."
                : isSignUp
                  ? "Sign Up"
                  : "Sign In"}
            </button>
          </form>

          <div className="auth-toggle">
            {isSignUp ? (
              <>
                Already have an account?{" "}
                <button
                  type="button"
                  onClick={() => {
                    setIsSignUp(false);
                    setError(null);
                    setSuccess(null);
                  }}
                  disabled={isSubmitting}
                >
                  Sign In
                </button>
              </>
            ) : (
              <>
                Don&apos;t have an account?{" "}
                <button
                  type="button"
                  onClick={() => {
                    setIsSignUp(true);
                    setError(null);
                    setSuccess(null);
                  }}
                  disabled={isSubmitting}
                >
                  Sign Up
                </button>
              </>
            )}
          </div>
        </div>
      </div>
    );
  }

  return <>{children}</>;
}
