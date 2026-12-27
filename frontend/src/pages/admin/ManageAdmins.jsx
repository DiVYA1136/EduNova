import UserManager from "./UserManager";

export default function ManageAdmins() {
  return <UserManager kind="admins" title="Administrators" singular="Administrator" />;
}
