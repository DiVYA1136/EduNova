import { Bell, BookOpen, ClipboardList, BarChart3, Layers, Presentation, ShieldCheck } from "lucide-react";
import BrandMark from "../../components/common/BrandMark";

/** "—— STUDENT PORTAL ——" */
function Ruled({ as: Tag = "p", children, className = "" }) {
  return (
    <div className={`flex items-center gap-4 ${className}`}>
      <span className="h-px flex-1 bg-cream-400" aria-hidden="true" />
      <Tag className="text-center font-sans text-xs font-bold uppercase tracking-[0.24em] text-ink-900 sm:text-sm">{children}</Tag>
      <span className="h-px flex-1 bg-cream-400" aria-hidden="true" />
    </div>
  );
}

function Heading({ title, subtitle, className = "" }) {
  return (
    <div className={className}>
      <h1 className="font-sans text-2xl font-bold tracking-tight text-ink-900 sm:text-3xl">{title}</h1>
      {subtitle && <p className="mt-1.5 text-sm text-ink-500 sm:text-base">{subtitle}</p>}
    </div>
  );
}

/** Campus photo on the left, curved white panel with a card on the right. On phones the photo becomes a banner. */
function StudentFrame({ title, subtitle, children }) {
  return (
    <div className="relative min-h-screen overflow-hidden bg-cream-50 md:flex">
      <div className="relative h-72 overflow-hidden bg-brand-800 md:absolute md:inset-y-0 md:left-0 md:h-auto md:w-[56%] lg:w-[62%]">
        <picture>
          <source media="(max-width: 640px)" srcSet="/auth/student-campus-sm.webp" />
          <img src="/auth/student-campus.webp" alt="" width="784" height="1033"
            className="absolute inset-0 h-full w-full object-cover object-[50%_50%] md:object-[50%_60%]" />
        </picture>
        <div className="absolute inset-0 bg-gradient-to-b from-brand-900/85 via-brand-900/35 to-transparent md:via-brand-900/20 md:to-60%" aria-hidden="true" />
      </div>
      <div className="absolute inset-x-0 top-0 px-5 pt-7 text-white md:w-[42%] md:px-8 md:pt-12 lg:w-[48%] lg:px-12 xl:px-16">
        <BrandMark className="text-3xl lg:text-4xl xl:text-5xl" markClass="h-9 w-11 text-[#2CC3CF] lg:h-11 lg:w-14 xl:h-14 xl:w-[4.25rem]" />
        <p className="mt-2 font-serif text-2xl font-bold leading-tight md:mt-4 md:text-3xl lg:text-4xl xl:text-5xl">Student Login</p>
        <span className="mt-4 hidden h-1 w-20 rounded-full bg-[#F2C66D] md:block" aria-hidden="true" />
        <p className="mt-4 hidden max-w-sm text-sm leading-relaxed text-white md:block lg:max-w-md lg:text-base xl:text-lg">
          Access your courses, grades, assignments, and learning resources all in one place.
        </p>
      </div>

      <main className="relative -mt-20 px-4 pb-10 md:ml-auto md:mt-0 md:flex md:min-h-screen md:w-[54%] md:items-center md:justify-center md:px-6 md:py-10 lg:w-[46%] lg:px-10">
        <div className="absolute -bottom-[20%] -left-10 -top-[20%] hidden w-[170%] rounded-[50%] bg-cream-50 md:block lg:-left-16" aria-hidden="true" />
        <div className="relative mx-auto w-full max-w-[33rem]">
          <div className="mb-7 hidden justify-center text-ink-900 md:flex"><BrandMark className="text-4xl lg:text-5xl" markClass="h-11 w-14 text-accent lg:h-14 lg:w-[4.25rem]" /></div>
          <div className="rounded-3xl bg-white p-5 shadow-[0_12px_40px_rgba(12,27,61,0.12)] sm:p-8 lg:px-12 lg:py-9">
            <Ruled className="mb-6">Student Portal</Ruled>
            <Heading title={title} subtitle={subtitle} className="mb-6" />
            {children}
          </div>
        </div>
      </main>
    </div>
  );
}

const INSTRUCTOR_AREAS = [
  { icon: Layers, label: "My Courses" },
  { icon: BarChart3, label: "Grades & Results" },
  { icon: ClipboardList, label: "Assignments" },
  { icon: Bell, label: "Announcements" },
  { icon: BookOpen, label: "Resources" },
];

/** Off-white page with an engraved campus on the left and the form card on the right. */
function InstructorFrame({ title, subtitle, children }) {
  const plain = title === "Instructor Login"; // the ruled line already says it
  return (
    <div className="relative flex min-h-screen flex-col overflow-hidden bg-cream-50">
      <img src="/auth/leaves.webp" alt="" width="160" height="250" className="pointer-events-none absolute left-0 top-0 hidden w-28 md:block xl:w-40" />
      <div className="relative flex flex-1 flex-col md:flex-row">
        <div className="relative hidden md:block md:w-[44%] lg:w-1/2">
          <img src="/auth/campus.webp" alt="" width="712" height="380" className="pointer-events-none absolute bottom-0 left-0 w-full max-w-[60rem]" />
          <div className="relative ml-auto w-[82%] pt-[14vh] lg:w-[72%] xl:w-[68%]">
            <p className="text-xs font-semibold uppercase tracking-[0.2em] text-ink-900 lg:text-sm">Welcome to</p>
            <p className="mt-2 font-serif text-3xl font-bold leading-tight text-ink-900 lg:text-5xl xl:text-6xl">Edunova Portal</p>
            <span className="mt-4 block h-1.5 w-16 rounded-full bg-accent" aria-hidden="true" />
            <p className="mt-6 flex items-center gap-3 text-xl font-bold text-ink-900 lg:text-2xl">
              <Presentation className="h-7 w-7 text-brand-800 lg:h-8 lg:w-8" aria-hidden="true" /> Instructor Login
            </p>
            <p className="mt-3 max-w-md text-sm leading-relaxed text-ink-900 lg:text-lg">Your central hub for courses, learning resources, grades, and campus updates.</p>
          </div>
        </div>
        <main className="relative flex flex-1 items-center justify-center px-4 py-8 md:px-6 lg:px-10">
          <div className="w-full max-w-[36rem] rounded-3xl bg-white/95 p-5 shadow-[0_10px_40px_rgba(44,40,30,0.10)] sm:p-9 lg:px-14 lg:py-10">
            <div className="mb-5 flex justify-center text-ink-900"><BrandMark className="text-3xl sm:text-4xl" markClass="h-10 w-12 text-accent sm:h-11 sm:w-14" /></div>
            <Ruled as={plain ? "h1" : "p"} className="mb-6">Instructor Login</Ruled>
            {!plain && <Heading title={title} subtitle={subtitle} className="mb-6" />}
            {children}
          </div>
        </main>
      </div>
      <img src="/auth/campus.webp" alt="" width="712" height="380" className="pointer-events-none mx-auto w-full max-w-md md:hidden" />
      <ul className="relative hidden border-t border-cream-300 bg-cream-50 px-6 py-6 md:flex" aria-label="What you can do in the instructor portal">
        {INSTRUCTOR_AREAS.map(({ icon: Icon, label }) => (
          <li key={label} className="flex flex-1 flex-col items-center justify-center gap-2 border-l border-cream-400 px-2 text-center text-xs font-semibold text-ink-900 first:border-l-0 lg:flex-row lg:gap-3 lg:text-base">
            <Icon className="h-6 w-6 shrink-0 text-brand-800 lg:h-7 lg:w-7" aria-hidden="true" /> {label}
          </li>
        ))}
      </ul>
    </div>
  );
}

/** White page in navy and red: portal name and dashboard drawing on the left, form on the right. */
function AdminFrame({ title, subtitle, children }) {
  return (
    <div className="flex min-h-screen items-center bg-white">
      <div className="mx-auto w-full max-w-[96rem] px-4 py-8 sm:px-8 md:grid md:grid-cols-2 md:px-0 md:py-10">
        <div className="flex flex-col md:border-r md:border-cream-300 md:px-8 lg:px-14 xl:px-24">
          <div className="text-center text-ink-900 md:text-left">
            <BrandMark serif={false} suffix="Portal" className="text-2xl min-[375px]:text-[1.7rem] lg:text-4xl xl:text-5xl" markClass="h-9 w-11 text-accent lg:h-12 lg:w-14 xl:h-14 xl:w-[4.25rem]" />
          </div>
          <p className="mt-4 inline-flex items-center gap-2.5 self-center rounded-full bg-[#FDE7E9] px-5 py-2 text-base font-semibold text-[#7A0F1B] md:self-start lg:text-xl">
            <ShieldCheck className="h-5 w-5 text-accent lg:h-6 lg:w-6" aria-hidden="true" /> Admin Portal
          </p>
          <span className="mt-6 hidden h-1.5 w-20 rounded-full bg-accent md:block" aria-hidden="true" />
          <p className="mt-6 hidden max-w-xs text-base leading-relaxed text-ink-900 md:block lg:text-xl">Administer, configure, and monitor your institution’s learning platform.</p>
          <img src="/auth/admin-desk.webp" alt="" width="640" height="380" className="mt-4 hidden w-full max-w-[36rem] md:block" />
        </div>
        <main className="mx-auto mt-8 flex w-full max-w-[40rem] flex-col justify-center md:mt-0 md:px-8 lg:px-12">
          <div className="mb-7 text-center">
            <h1 className="inline-flex items-center gap-3 text-left font-sans text-2xl font-bold tracking-tight text-ink-900 sm:gap-4 sm:text-3xl xl:text-4xl">
              <Layers className="h-9 w-9 shrink-0 text-accent sm:h-11 sm:w-11" aria-hidden="true" /> {title}
            </h1>
            {subtitle && <p className="mt-2 text-sm text-ink-500 sm:text-base">{subtitle}</p>}
          </div>
          {children}
        </main>
      </div>
    </div>
  );
}

const FRAMES = { student: StudentFrame, instructor: InstructorFrame, admin: AdminFrame };

/** Shared frame for sign-in, registration, verification, and password pages: one look per portal. */
export default function AuthShell({ variant = "student", ...props }) {
  const Frame = FRAMES[variant] || StudentFrame;
  return <Frame {...props} />;
}
