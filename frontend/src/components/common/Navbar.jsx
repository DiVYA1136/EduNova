import { LogOut, Menu } from "lucide-react";
import { Link, useLocation, useNavigate } from "react-router-dom";
import { loginPathFor, useAuth } from "../../context/AuthContext";
import { APP_NAME } from "../../utils/brand";
import NotificationBell from "./NotificationBell";

const CRUMB_LABELS = [
  [/^\/admin\/?$/, "Dashboard"],
  [/^\/admin\/messages/, "Messages"],
  [/^\/admin\/courses/, "Courses"],
  [/^\/admin\/enrollments/, "Enrollment Requests"],
  [/^\/admin\/audit/, "Audit Log"],
  [/^\/admin\/logins/, "Login History"],
  [/^\/admin\/access-codes/, "Access Codes"],
  [/^\/admin\/admins/, "Admin Management"],
  [/^\/admin\/instructors/, "Instructor Management"],
  [/^\/admin\/students/, "Student Management"],
  [/^\/admin\/notifications/, "Notifications"],
  [/^\/admin\/profile/, "My Profile"],
  [/^\/instructor\/?$/, "Dashboard"],
  [/^\/instructor\/courses\/[^/]+/, "Course Detail"],
  [/^\/instructor\/courses/, "My Courses"],
  [/^\/instructor\/materials/, "Course Materials"],
  [/^\/instructor\/assignments\/[^/]+/, "Submissions"],
  [/^\/instructor\/assignments/, "Assignments"],
  [/^\/instructor\/assessments\/[^/]+\/submissions/, "Submissions"],
  [/^\/instructor\/assessments/, "Assessments"],
  [/^\/instructor\/question-generator/, "AI Question Generator"],
  [/^\/instructor\/question-review/, "Question Review"],
  [/^\/instructor\/question-bank/, "Question Bank"],
  [/^\/instructor\/answer-review/, "Answer Review"],
  [/^\/instructor\/results\/[^/]+/, "Result Details"],
  [/^\/instructor\/performance/, "Student Performance"],
  [/^\/instructor\/reports/, "Reports"],
  [/^\/instructor\/messages/, "Messages"],
  [/^\/instructor\/enrollments/, "Enrollment Requests"],
  [/^\/instructor\/notifications/, "Notifications"],
  [/^\/instructor\/profile/, "My Profile"],
  [/^\/student\/?$/, "Dashboard"],
  [/^\/student\/messages/, "Messages"],
  [/^\/student\/courses\/[^/]+/, "Learning Materials"],
  [/^\/student\/courses/, "My Courses"],
  [/^\/student\/catalog/, "Course Catalog"],
  [/^\/student\/assessments\/[^/]+\/take/, "Assessment"],
  [/^\/student\/assessments/, "Assessments"],
  [/^\/student\/assignments/, "Assignments"],
  [/^\/student\/practice/, "Practice"],
  [/^\/student\/results\/[^/]+/, "Result Details"],
  [/^\/student\/results/, "My Results"],
  [/^\/student\/recommendations/, "Recommendations"],
  [/^\/student\/notifications/, "Notifications"],
  [/^\/student\/profile/, "My Profile"],
];

function pageTitle(pathname) {
  const match = CRUMB_LABELS.find(([re]) => re.test(pathname));
  return match ? match[1] : "Portal";
}

export default function Navbar({ onMenu }) {
  const { user, logout } = useAuth();
  const navigate = useNavigate();
  const { pathname } = useLocation();
  const initials = user?.full_name?.split(" ").map((p) => p[0]).slice(0, 2).join("").toUpperCase();
  const home = `/${user?.role?.toLowerCase() || ""}`;

  return (
    <header className="sticky top-0 z-20 flex h-16 shrink-0 items-center justify-between border-b border-cream-300 bg-cream-50/90 px-4 backdrop-blur sm:px-6 lg:px-8">
      <div className="flex items-center gap-3">
        <button
          className="rounded-xl p-2 text-ink-700 hover:bg-cream-200 lg:hidden"
          onClick={onMenu}
          aria-label="Open menu"
        >
          <Menu className="h-5 w-5" />
        </button>
        <nav aria-label="Breadcrumb" className="hidden items-center gap-2 text-sm sm:flex">
          <Link to={home} className="font-semibold text-brand-700 hover:text-brand-900">
            {APP_NAME}
          </Link>
          <span className="text-ink-400">/</span>
          <span className="font-medium text-ink-900">{pageTitle(pathname)}</span>
        </nav>
      </div>

      <div className="flex items-center gap-2 sm:gap-3">
        <NotificationBell base={home} />
        <Link
          to={`${home}/profile`}
          className="flex items-center gap-3 rounded-xl px-2 py-1.5 transition hover:bg-cream-200/70"
          title="My profile"
        >
          <div className="hidden text-right sm:block">
            <p className="text-sm font-semibold text-ink-900">{user?.full_name}</p>
            <p className="text-xs text-ink-500">{user?.email}</p>
          </div>
          <div className="flex h-9 w-9 items-center justify-center rounded-full border border-brand-200 bg-brand-100 text-xs font-bold text-brand-900">
            {initials}
          </div>
        </Link>
        <button
          className="btn-ghost px-2.5 text-ink-700"
          onClick={() => {
            const role = user?.role;
            logout();
            navigate(loginPathFor(role));
          }}
          title="Sign out"
        >
          <LogOut className="h-4 w-4" />
          <span className="hidden sm:inline">Sign out</span>
        </button>
      </div>
    </header>
  );
}
