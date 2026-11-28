
import Link from "next/link";
import LogoutButton from "@/components/auth/LogoutButton";

interface DashboardHeaderProps {
  name: string;
  email: string;
}

export default function DashboardHeader({
  name,
  email,
}: DashboardHeaderProps) {
  const initials = name
    .trim()
    .split(/\s+/)
    .slice(0, 2)
    .map((part) => part[0])
    .join("")
    .toUpperCase();

  return (
    <header className="dashboard-topbar">
      <div className="dashboard-breadcrumb">
        <span>Workspace</span>
        <span>/</span>
        <strong>Overview</strong>
      </div>

      <div className="dashboard-topbar-actions">
        <Link href="/dashboard#profile" className="dashboard-user">
          <div className="dashboard-avatar">
            {initials || "U"}
          </div>

          <div className="dashboard-user-details">
            <span>{name}</span>
            <small>{email}</small>
          </div>
        </Link>

        <LogoutButton />
      </div>
    </header>
  );
}
