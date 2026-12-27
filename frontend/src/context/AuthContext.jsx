import { createContext, useCallback, useContext, useEffect, useMemo, useState } from "react";
import ErrorState from "../components/common/ErrorState";
import { errorMessage } from "../services/api";
import { authService } from "../services/authService";

const AuthContext = createContext(null);

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null);
  const [loading, setLoading] = useState(authService.hasToken());
  const [bootError, setBootError] = useState("");

  const restore = useCallback(() => {
    if (!authService.hasToken()) return;
    setLoading(true);
    setBootError("");
    authService
      .me()
      .then(setUser)
      .catch((e) => {
        const status = e.response?.status;
        // Only a rejected token ends the session. A network error, timeout or 5xx (e.g. a cold start)
        // must not throw away a valid session -- students may be reloading mid-exam.
        if (status === 401 || status === 403) authService.logout();
        else setBootError(errorMessage(e, "Cannot reach the server."));
      })
      .finally(() => setLoading(false));
  }, []);

  useEffect(restore, [restore]);

  const login = useCallback(async (email, password, portal, gateToken) => {
    const u = await authService.login(email, password, portal, gateToken);
    setUser(u);
    return u;
  }, []);

  const register = useCallback(async (payload) => {
    const u = await authService.register(payload);
    setUser(u);
    return u;
  }, []);

  const logout = useCallback(() => {
    authService.signOut();
    setUser(null);
  }, []);

  const value = useMemo(() => ({ user, loading, login, register, logout, updateUser: setUser }), [user, loading, login, register, logout]);
  if (bootError) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-cream-50 p-6">
        <div className="w-full max-w-md">
          <ErrorState message={`${bootError} Your session is kept; try again in a moment.`} onRetry={restore} />
        </div>
      </div>
    );
  }
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export const useAuth = () => useContext(AuthContext);

export const homeFor = (role) =>
  ({ ADMIN: "/admin", INSTRUCTOR: "/instructor", STUDENT: "/student" })[role] || "/login";

/** Each role has its own sign-in page. */
export const loginPathFor = (role) =>
  ({ ADMIN: "/admin/login", INSTRUCTOR: "/instructor/login" })[role] || "/login";

/** Where a signed-in user goes next: the forced password change comes before everything else. */
export const landingFor = (user) => (user.must_change_password ? "/change-password" : homeFor(user.role));
