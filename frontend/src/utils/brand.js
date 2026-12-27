/** Product name shown in the interface. Emails use APP_NAME from backend/.env. */
export const APP_NAME = "Edunova";
export const APP_TAGLINE = "Student Learning and Performance Analytics";

/** Sign-in page for each role (used in the credentials hand-over and redirects). */
// Where each role starts signing in (admins and instructors start with the access-code step).
export const LOGIN_PATHS = { ADMIN: "/admin/login", INSTRUCTOR: "/instructor/verify", STUDENT: "/login" };
