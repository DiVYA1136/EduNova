import { NavLink } from "react-router-dom";
import { BarChart3, BookOpen, ClipboardCheck, ClipboardList, Dumbbell, FileBarChart, FileText, FileUp, Inbox, KeySquare, LayoutDashboard, Library, Lightbulb, ListChecks, LogIn, MessageSquare, ScrollText, ShieldCheck, Sparkles, Trophy, UserCog, Users, X } from "lucide-react";
import { useEffect, useState } from "react";
import { useAuth } from "../../context/AuthContext";
import { messageService } from "../../services/messageService";
import { APP_NAME } from "../../utils/brand";
import { BookMark } from "./BrandMark";

const NAV = {
  ADMIN: [
    { to: "/admin", label: "Dashboard", icon: LayoutDashboard, end: true },
    { to: "/admin/messages", label: "Messages", icon: MessageSquare, badge: "messages" },
    { to: "/admin/courses", label: "Courses", icon: BookOpen },
    { to: "/admin/enrollments", label: "Enrollment Requests", icon: Inbox },
    { to: "/admin/audit", label: "Audit Log", icon: ScrollText },
    { to: "/admin/logins", label: "Login History", icon: LogIn },
    { to: "/admin/access-codes", label: "Access Codes", icon: KeySquare },
    { section: "User Management" },
    { to: "/admin/admins", label: "Admin Management", icon: ShieldCheck },
    { to: "/admin/instructors", label: "Instructor Management", icon: UserCog },
    { to: "/admin/students", label: "Student Management", icon: Users },
  ],
  INSTRUCTOR: [
    { to: "/instructor", label: "Dashboard", icon: LayoutDashboard, end: true },
    { to: "/instructor/courses", label: "My Courses", icon: BookOpen },
    { to: "/instructor/materials", label: "Course Materials", icon: FileUp },
    { to: "/instructor/assignments", label: "Assignments", icon: FileText },
    { to: "/instructor/assessments", label: "Assessments", icon: ClipboardList },
    { to: "/instructor/question-generator", label: "AI Question Generator", icon: Sparkles },
    { to: "/instructor/question-review", label: "Question Review", icon: ListChecks },
    { to: "/instructor/question-bank", label: "Question Bank", icon: Library },
    { to: "/instructor/performance", label: "Student Performance", icon: BarChart3 },
    { to: "/instructor/reports", label: "Reports", icon: FileBarChart },
    { to: "/instructor/messages", label: "Messages", icon: MessageSquare, badge: "messages" },
    { to: "/instructor/enrollments", label: "Enrollment Requests", icon: Inbox },
  ],
  STUDENT: [
    { to: "/student", label: "Dashboard", icon: LayoutDashboard, end: true },
    { to: "/student/messages", label: "Messages", icon: MessageSquare, badge: "messages" },
    { to: "/student/courses", label: "My Courses", icon: BookOpen },
    { to: "/student/catalog", label: "Course Catalog", icon: Library },
    { to: "/student/assessments", label: "Assessments", icon: ClipboardCheck },
    { to: "/student/assignments", label: "Assignments", icon: FileText },
    { to: "/student/practice", label: "Practice", icon: Dumbbell },
    { to: "/student/results", label: "My Results", icon: Trophy },
    { to: "/student/recommendations", label: "Recommendations", icon: Lightbulb },
  ],
};

export default function Sidebar({ open, onClose }) {
  const { user } = useAuth();
  const items = NAV[user?.role] || [];
  const [unreadMessages, setUnreadMessages] = useState(0);

  useEffect(() => {
    if (!user) return undefined;
    const load = () => messageService.unreadCount().then(setUnreadMessages).catch(() => {});
    load();
    const t = setInterval(load, 30000);
    return () => clearInterval(t);
  }, [user]);

  return (
    <>
      {open && <div className="fixed inset-0 z-30 bg-ink-900/50 backdrop-blur-[1px] lg:hidden" onClick={onClose} />}
      <aside
        className={`fixed inset-y-0 left-0 z-40 flex w-64 shrink-0 flex-col border-r border-brand-950 bg-brand-900 text-white transition-transform duration-200 lg:static lg:translate-x-0 ${
          open ? "translate-x-0" : "-translate-x-full"
        }`}
      >
        <div className="flex h-16 items-center justify-between border-b border-white/10 px-5">
          <div className="flex items-center gap-3">
            <div className="flex h-9 w-9 items-center justify-center rounded-xl border border-white/15 bg-white/10 text-white">
              <BookMark className="h-5 w-6" />
            </div>
            <div>
              <p className="font-display text-sm font-bold tracking-tight text-white">{APP_NAME}</p>
              <p className="text-[10px] font-semibold uppercase tracking-[0.14em] text-white/70">
                {user?.role?.toLowerCase()} portal
              </p>
            </div>
          </div>
          <button
            className="rounded-lg p-1.5 text-white/80 hover:bg-white/10 hover:text-white lg:hidden"
            onClick={onClose}
            aria-label="Close menu"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        <nav className="flex-1 space-y-1 overflow-y-auto px-3 py-4">
          {items.map(({ to, label, icon: Icon, end, badge, section }) =>
            section ? (
              <p
                key={section}
                className="px-3.5 pb-1 pt-4 text-[10px] font-semibold uppercase tracking-[0.14em] text-white/60"
              >
                {section}
              </p>
            ) : (
              <NavLink
                key={to}
                to={to}
                end={end}
                onClick={onClose}
                className={({ isActive }) =>
                  `flex items-center gap-3 rounded-xl px-3.5 py-2.5 text-sm font-medium transition-all ${
                    isActive
                      ? "border border-white/15 bg-white/[0.12] text-white shadow-sm"
                      : "border border-transparent text-white/80 hover:bg-white/[0.06] hover:text-white"
                  }`
                }
              >
                <Icon className="h-4 w-4 shrink-0 opacity-90" />
                <span className="flex-1 truncate">{label}</span>
                {badge === "messages" && unreadMessages > 0 && (
                  <span
                    className="rounded-full bg-brand-500 px-2 py-0.5 text-[11px] font-semibold text-white"
                    aria-label={`${unreadMessages} unread messages`}
                  >
                    {unreadMessages}
                  </span>
                )}
              </NavLink>
            )
          )}
        </nav>

        <div className="flex items-center justify-between border-t border-white/10 px-5 py-3.5 text-xs text-white/70">
          <span>Term 2026–27</span>
          <span className="rounded-full border border-white/10 bg-white/10 px-2.5 py-0.5 text-[11px] font-medium text-white/90">
            v2.4
          </span>
        </div>
      </aside>
    </>
  );
}
