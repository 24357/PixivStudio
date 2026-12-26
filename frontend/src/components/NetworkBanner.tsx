import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { RefreshCw, Settings2, WifiOff } from "lucide-react";
import { useApp } from "../context/AppContext";
import { Button } from "./ui";

export function NetworkBanner() {
  const { networkStatus, refreshNetwork } = useApp();
  const navigate = useNavigate();
  const [refreshing, setRefreshing] = useState(false);

  if (!networkStatus || networkStatus.pixiv_reachable !== false) return null;

  async function refresh() {
    if (refreshing) return;
    setRefreshing(true);
    try {
      await refreshNetwork();
    } finally {
      setRefreshing(false);
    }
  }

  return (
    <div className="network-banner" role="status">
      <div className="network-banner-icon">
        <WifiOff size={18} />
      </div>
      <div className="network-banner-copy">
        <strong>当前无法访问 Pixiv</strong>
        <span>{networkStatus.message}</span>
      </div>
      <div className="network-banner-actions">
        <Button variant="secondary" size="sm" loading={refreshing} onClick={() => void refresh()}>
          <RefreshCw size={14} /> 重新检测
        </Button>
        <Button variant="ghost" size="sm" onClick={() => navigate("/settings")}>
          <Settings2 size={14} /> 代理设置
        </Button>
      </div>
    </div>
  );
}
