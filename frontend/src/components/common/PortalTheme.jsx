import { useLayoutEffect } from "react";
import { useLocation } from "react-router-dom";
import { useAuth } from "../../context/AuthContext";

/** Puts the current portal on <html data-portal>, which selects its colours in index.css. */
export default function PortalTheme() {
  const { pathname } = useLocation();
  const { user } = useAuth();
  const role = pathname === "/change-password" ? user?.role : null;
  const portal = pathname.startsWith("/admin") || pathname === "/setup" || role === "ADMIN" ? "admin"
    : pathname.startsWith("/instructor") || role === "INSTRUCTOR" ? "instructor" : "student";
  useLayoutEffect(() => { document.documentElement.dataset.portal = portal; }, [portal]);
  return null;
}
