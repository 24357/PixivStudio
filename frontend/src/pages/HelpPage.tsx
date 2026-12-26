import { useEffect, useMemo, useState } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import {
  ArrowLeft,
  BookOpen,
  CircleHelp,
  Command,
  Download,
  Images,
  Info,
  ListChecks,
  LogIn,
  Monitor,
  Rocket,
  Search,
  ShieldCheck,
  type LucideIcon,
} from "lucide-react";
import { APP_NAME, APP_PRODUCER, APP_QQ_GROUP } from "../lib/about";
import { HELP_TOPICS, type HelpBlock, type HelpTopic } from "../lib/helpDocs";
import { classNames } from "../lib/format";
import { Badge, Button } from "../components/ui";

const TOPIC_ICONS: Record<string, LucideIcon> = {
  start: Rocket,
  login: LogIn,
  download: Download,
  queue: ListChecks,
  images: Images,
  wallpaper: Monitor,
  command: Command,
  privacy: ShieldCheck,
  faq: CircleHelp,
  about: Info,
};

function topicIcon(topic: HelpTopic): LucideIcon {
  return TOPIC_ICONS[topic.icon] ?? BookOpen;
}

function blockSearchText(block: HelpBlock): string {
  if (block.type === "paragraph") {
    return block.text;
  }
  if (block.type === "callout") {
    return `${block.title ?? ""} ${block.text}`;
  }
  return block.items.join(" ");
}

function topicSearchText(topic: HelpTopic): string {
  return [
    topic.title,
    topic.summary,
    ...topic.sections.flatMap((section) => [
      section.heading,
      ...section.blocks.map(blockSearchText),
    ]),
  ].join(" ");
}

export function HelpPage() {
  const navigate = useNavigate();
  const [searchParams, setSearchParams] = useSearchParams();
  const [helpSearch, setHelpSearch] = useState("");
  const requestedTopic = searchParams.get("topic");
  const activeTopic =
    HELP_TOPICS.find((topic) => topic.id === requestedTopic) ?? HELP_TOPICS[0];
  const activeIndex = HELP_TOPICS.findIndex((topic) => topic.id === activeTopic.id);
  const ActiveIcon = topicIcon(activeTopic);

  const filteredTopics = useMemo(() => {
    const text = helpSearch.trim().toLocaleLowerCase();
    if (!text) return HELP_TOPICS;
    return HELP_TOPICS.filter((topic) =>
      topicSearchText(topic).toLocaleLowerCase().includes(text),
    );
  }, [helpSearch]);

  useEffect(() => {
    const container = document.querySelector(".page-scroll");
    container?.scrollTo({ top: 0, behavior: "smooth" });
  }, [activeTopic.id]);

  function selectTopic(topicId: string) {
    setSearchParams({ topic: topicId }, { replace: true });
  }

  function goToTopic(offset: number) {
    const next = HELP_TOPICS[(activeIndex + offset + HELP_TOPICS.length) % HELP_TOPICS.length];
    selectTopic(next.id);
  }

  return (
    <div className="page-container help-page">
      <div className="page-head">
        <div>
          <h1 className="page-title">使用教程</h1>
          <p className="page-subtitle">
            从登录、下载到图片库、壁纸与隐私，一份写给 {APP_NAME} 的使用说明。
          </p>
        </div>
        <div className="page-head-actions">
          <Button
            variant="secondary"
            onClick={() => navigate("/settings?category=about")}
          >
            <ArrowLeft size={15} /> 返回设置
          </Button>
        </div>
      </div>

      <div className="help-layout">
        <aside className="card help-sidebar" aria-label="教程目录">
          <div className="toolbar-search help-search">
            <Search size={15} />
            <input
              value={helpSearch}
              onChange={(event) => setHelpSearch(event.target.value)}
              placeholder="搜索教程主题或关键词…"
              aria-label="搜索使用教程"
            />
            {helpSearch ? (
              <button
                type="button"
                className="input-clear"
                onClick={() => setHelpSearch("")}
                aria-label="清除教程搜索"
              >
                ×
              </button>
            ) : null}
          </div>
          <nav className="help-topic-list">
            {filteredTopics.map((topic) => {
              const Icon = topicIcon(topic);
              const active = topic.id === activeTopic.id;
              return (
                <button
                  type="button"
                  key={topic.id}
                  className={classNames("help-topic", active && "is-active")}
                  onClick={() => selectTopic(topic.id)}
                  aria-current={active ? "page" : undefined}
                >
                  <span className="help-topic-icon">
                    <Icon size={16} />
                  </span>
                  <span className="help-topic-copy">
                    <strong>{topic.title}</strong>
                    <span>{topic.summary}</span>
                  </span>
                </button>
              );
            })}
            {filteredTopics.length === 0 ? (
              <div className="help-empty">没有匹配的教程主题。</div>
            ) : null}
          </nav>
          <div className="help-sidebar-foot">
            <span>制作人：{APP_PRODUCER}</span>
            <span>QQ 讨论群：{APP_QQ_GROUP}</span>
          </div>
        </aside>

        <article className="card help-article">
          <header className="help-article-head">
            <div className="help-article-icon">
              <ActiveIcon size={24} />
            </div>
            <div>
              <div className="help-article-eyebrow">使用教程</div>
              <h2>{activeTopic.title}</h2>
              <p>{activeTopic.summary}</p>
            </div>
            <Badge tone="success">本地优先</Badge>
          </header>

          <div className="help-article-body">
            {activeTopic.sections.map((section) => (
              <section className="help-section" key={section.heading}>
                <h3>{section.heading}</h3>
                {section.blocks.map((block, index) => {
                  if (block.type === "paragraph") {
                    return <p key={index}>{block.text}</p>;
                  }
                  if (block.type === "bullets") {
                    return (
                      <ul key={index}>
                        {block.items.map((item) => (
                          <li key={item}>{item}</li>
                        ))}
                      </ul>
                    );
                  }
                  if (block.type === "steps") {
                    return (
                      <ol className="help-steps" key={index}>
                        {block.items.map((item) => (
                          <li key={item}>{item}</li>
                        ))}
                      </ol>
                    );
                  }
                  return (
                    <div
                      className={classNames(
                        "help-callout",
                        block.tone === "warning" && "help-callout-warning",
                      )}
                      key={index}
                    >
                      {block.title ? <strong>{block.title}</strong> : null}
                      <span>{block.text}</span>
                    </div>
                  );
                })}
              </section>
            ))}
          </div>

          <footer className="help-article-foot">
            <div className="help-pager">
              <Button
                variant="secondary"
                onClick={() => goToTopic(-1)}
                disabled={HELP_TOPICS.length < 2}
              >
                <ArrowLeft size={15} /> 上一篇
              </Button>
              <Button
                variant="secondary"
                onClick={() => goToTopic(1)}
                disabled={HELP_TOPICS.length < 2}
              >
                下一篇
              </Button>
            </div>
            <div className="help-article-meta">
              <span>{APP_PRODUCER}</span>
              <span>QQ 群 {APP_QQ_GROUP}</span>
            </div>
          </footer>
        </article>
      </div>
    </div>
  );
}
