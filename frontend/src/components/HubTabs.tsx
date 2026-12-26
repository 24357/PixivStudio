import { Link, useLocation } from "react-router-dom";
import { activeHub, activeHubTab } from "../lib/navigation";
import { classNames } from "../lib/format";

export function HubTabs() {
  const location = useLocation();
  const hub = activeHub(location.pathname);
  if (!hub?.tabs?.length) return null;
  const current = activeHubTab(hub, location.pathname);
  return (
    <nav className="hub-tabs" aria-label={`${hub.label}导航`}>
      {hub.tabs.map((tab) => {
        const active = current?.to === tab.to;
        return (
          <Link
            key={tab.to}
            to={tab.to}
            className={classNames("hub-tab", active && "active")}
            aria-current={active ? "page" : undefined}
          >
            {tab.label}
          </Link>
        );
      })}
    </nav>
  );
}
