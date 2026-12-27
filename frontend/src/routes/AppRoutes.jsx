import { Navigate, Route, Routes } from "react-router-dom";
import Layout from "../components/common/Layout";
import Loader from "../components/common/Loader";
import { homeFor, useAuth } from "../context/AuthContext";
import AdminDashboard from "../pages/admin/AdminDashboard";
import ManageAdmins from "../pages/admin/ManageAdmins";
import ManageCourses from "../pages/admin/ManageCourses";
import ManageInstructors from "../pages/admin/ManageInstructors";
import ManageStudents from "../pages/admin/ManageStudents";
import Login from "../pages/auth/Login";
import VerifyCode from "../pages/auth/VerifyCode";
import PortalEntry from "../pages/auth/PortalEntry";
import FirstAdminSetup from "../pages/auth/FirstAdminSetup";
import AccessCodes from "../pages/admin/AccessCodes";
import Register from "../pages/auth/Register";
import Assessments from "../pages/instructor/Assessments";
import CourseDetail from "../pages/instructor/CourseDetail";
import InstructorDashboard from "../pages/instructor/InstructorDashboard";
import InstructorCourses from "../pages/instructor/MyCourses";
import StudentPerformance from "../pages/instructor/StudentPerformance";
import Submissions from "../pages/instructor/Submissions";
import UploadMaterials from "../pages/instructor/UploadMaterials";
import QuestionGenerator from "../pages/instructor/QuestionGenerator";
import QuestionReview from "../pages/instructor/QuestionReview";
import QuestionBank from "../pages/instructor/QuestionBank";
import AnswerReview from "../pages/instructor/AnswerReview";
import Reports from "../pages/instructor/Reports";
import NotFound from "../pages/NotFound";
import ResultView from "../pages/ResultView";
import StudentAssessments from "../pages/student/Assessments";
import LearningMaterials from "../pages/student/LearningMaterials";
import StudentCourses from "../pages/student/MyCourses";
import MyResults from "../pages/student/MyResults";
import Recommendations from "../pages/student/Recommendations";
import StudentDashboard from "../pages/student/StudentDashboard";
import TakeAssessment from "../pages/student/TakeAssessment";
import ProtectedRoute from "./ProtectedRoute";
import AuditLog from "../pages/admin/AuditLog";
import LoginHistory from "../pages/admin/LoginHistory";
import EnrollmentRequests from "../pages/EnrollmentRequests";
import Notifications from "../pages/Notifications";
import Profile from "../pages/Profile";
import Messages from "../pages/Messages";
import InstructorAssignments from "../pages/instructor/Assignments";
import AssignmentSubmissions from "../pages/instructor/AssignmentSubmissions";
import StudentAssignments from "../pages/student/Assignments";
import Practice from "../pages/student/Practice";
import ForgotPassword from "../pages/auth/ForgotPassword";
import ResetPassword from "../pages/auth/ResetPassword";
import CourseCatalog from "../pages/student/CourseCatalog";
import ChangePassword from "../pages/auth/ChangePassword";

function Home() {
  const { user, loading } = useAuth();
  if (loading) return <Loader full />;
  return user ? <Navigate to={homeFor(user.role)} replace /> : <PortalEntry />;
}

export default function AppRoutes() {
  return (
    <Routes>
      <Route path="/" element={<Home />} />
      <Route path="/login" element={<Login portal="STUDENT" />} />
      <Route path="/instructor/login" element={<Login portal="INSTRUCTOR" />} />
      <Route path="/admin/login" element={<Login portal="ADMIN" />} />
      <Route path="/instructor/verify" element={<VerifyCode portal="INSTRUCTOR" />} />
      <Route path="/admin/verify" element={<VerifyCode portal="ADMIN" />} />
      <Route path="/setup" element={<FirstAdminSetup />} />
      <Route path="/change-password" element={<ChangePassword />} />
      <Route path="/register" element={<Register />} />
      <Route path="/forgot-password" element={<ForgotPassword />} />
      <Route path="/reset-password" element={<ResetPassword />} />
      <Route path="/setup-password" element={<ResetPassword setup />} />

      <Route element={<ProtectedRoute roles={["ADMIN"]} />}>
        <Route path="/admin" element={<Layout />}>
          <Route index element={<AdminDashboard />} />
          <Route path="admins" element={<ManageAdmins />} />
          <Route path="students" element={<ManageStudents />} />
          <Route path="instructors" element={<ManageInstructors />} />
          <Route path="courses" element={<ManageCourses />} />
          <Route path="enrollments" element={<EnrollmentRequests />} />
          <Route path="audit" element={<AuditLog />} />
          <Route path="logins" element={<LoginHistory />} />
          <Route path="access-codes" element={<AccessCodes />} />
          <Route path="notifications" element={<Notifications />} />
          <Route path="profile" element={<Profile />} />
          <Route path="messages" element={<Messages />} />
        </Route>
      </Route>

      <Route element={<ProtectedRoute roles={["INSTRUCTOR"]} />}>
        <Route path="/instructor" element={<Layout />}>
          <Route index element={<InstructorDashboard />} />
          <Route path="courses" element={<InstructorCourses />} />
          <Route path="courses/:id" element={<CourseDetail />} />
          <Route path="materials" element={<UploadMaterials />} />
          <Route path="question-generator" element={<QuestionGenerator />} />
          <Route path="question-review" element={<QuestionReview />} />
          <Route path="question-bank" element={<QuestionBank />} />
          <Route path="answer-review" element={<AnswerReview />} />
          <Route path="generate" element={<Navigate to="/instructor/question-generator" replace />} /> {/* old link */}
          <Route path="questions" element={<Navigate to="/instructor/question-bank" replace />} /> {/* old link */}
          <Route path="assessments" element={<Assessments />} />
          <Route path="assessments/:id/submissions" element={<Submissions />} />
          <Route path="results/:attemptId" element={<ResultView />} />
          <Route path="performance" element={<StudentPerformance />} />
          <Route path="reports" element={<Reports />} />
          <Route path="assignments" element={<InstructorAssignments />} />
          <Route path="assignments/:id" element={<AssignmentSubmissions />} />
          <Route path="enrollments" element={<EnrollmentRequests />} />
          <Route path="notifications" element={<Notifications />} />
          <Route path="profile" element={<Profile />} />
          <Route path="messages" element={<Messages />} />
        </Route>
      </Route>

      <Route element={<ProtectedRoute roles={["STUDENT"]} />}>
        <Route path="/student" element={<Layout />}>
          <Route index element={<StudentDashboard />} />
          <Route path="courses" element={<StudentCourses />} />
          <Route path="courses/:id" element={<LearningMaterials />} />
          <Route path="assessments" element={<StudentAssessments />} />
          <Route path="assessments/:id/take" element={<TakeAssessment />} />
          <Route path="results" element={<MyResults />} />
          <Route path="results/:attemptId" element={<ResultView />} />
          <Route path="recommendations" element={<Recommendations />} />
          <Route path="catalog" element={<CourseCatalog />} />
          <Route path="assignments" element={<StudentAssignments />} />
          <Route path="practice" element={<Practice />} />
          <Route path="notifications" element={<Notifications />} />
          <Route path="profile" element={<Profile />} />
          <Route path="messages" element={<Messages />} />
        </Route>
      </Route>

      <Route path="*" element={<NotFound />} />
    </Routes>
  );
}
