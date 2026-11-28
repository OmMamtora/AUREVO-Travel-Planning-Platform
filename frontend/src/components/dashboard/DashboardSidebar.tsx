
import Link from "next/link";

const navigation = [
  {
    label: "WORKSPACE",
    items: [
      { name: "Overview", href: "/dashboard", icon: "⌂", active: true },
      { name: "My Journeys", href: "/dashboard#journeys", icon: "◇" },
      { name: "Plan a Trip", href: "/dashboard#plan-trip", icon: "＋" },
    ],
  },
  {
    label: "DISCOVER",
    items: [
      { name: "Explore", href: "/dashboard#explore", icon: "◎" },
    ],
  },
  {
    label: "ACCOUNT",
    items: [
      { name: "Profile & Settings", href: "/dashboard#profile", icon: "♙" },
    ],
  },
];

export default function DashboardSidebar() {
  return (
    <aside className="dashboard-sidebar">
      <Link href="/" className="dashboard-brand">
        AUREVO<span>.</span>
      </Link>

      <div className="sidebar-caption">YOUR PERSONAL TRAVEL SPACE</div>

      <nav className="dashboard-navigation">
        {navigation.map((group) => (
          <div className="sidebar-group" key={group.label}>
            <p className="sidebar-group-label">{group.label}</p>

            {group.items.map((item) => (
              <Link
                href={item.href}
                key={item.name}
                className={`sidebar-link ${item.active ? "sidebar-link-active" : ""}`}
              >
                <span className="sidebar-icon">{item.icon}</span>
                <span>{item.name}</span>
                {item.active && <span className="sidebar-active-indicator" />}
              </Link>
            ))}
          </div>
        ))}
      </nav>

      <div className="sidebar-bottom">
        <div className="sidebar-travel-note">
          <span className="sidebar-note-icon">✳</span>
          <p>Life is short.</p>
          <p>Make every journey count.</p>
        </div>

        <Link href="/" className="sidebar-home-link">
          ← Back to AUREVO
        </Link>
      </div>
    </aside>
  );
}
