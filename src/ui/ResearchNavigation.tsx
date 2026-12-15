import { ChevronDown, GitFork, Menu, X } from "lucide-react";
import { useRef } from "react";
import { scopedRoute, type StateCode } from "../pilot/scopes";

const direct = [
  ["overview", "Overview"],
  ["provider-explorer", "Providers"],
  ["community-population-explorer", "Population"],
  ["financial-operational-explorer", "Finance"],
] as const;

const sections = [
  {
    title: "Simulations",
    links: [
      ["hospital-explorer", "Hospital Explorer"],
      ["impact-simulator", "Impact Simulator"],
    ],
  },
  {
    title: "Research & Methods",
    links: [
      ["data-sources", "Data Sources"],
      ["community-reports", "Community Reports"],
      ["methodology", "Methodology"],
      ["about", "About"],
    ],
  },
] as const;

export function ResearchNavigation({
  page,
  open,
  setOpen,
  state,
}: {
  page: string;
  open: boolean;
  setOpen: (open: boolean) => void;
  state: StateCode;
}) {
  const navigation = useRef<HTMLElement>(null);
  const menu = useRef<HTMLButtonElement>(null);

  function closeSections() {
    for (const disclosure of navigation.current?.querySelectorAll<HTMLDetailsElement>(
      "details[open]",
    ) ?? [])
      disclosure.open = false;
  }

  function close() {
    closeSections();
    setOpen(false);
  }

  return (
    <header
      className="research-header"
      onKeyDown={(event) => {
        if (event.key !== "Escape") return;
        const disclosure =
          navigation.current?.querySelector<HTMLDetailsElement>(
            "details[open]:focus-within",
          );
        if (disclosure) {
          disclosure.open = false;
          disclosure.querySelector("summary")?.focus();
        } else if (open) {
          close();
          menu.current?.focus();
        }
      }}
    >
      <div className="research-nav-row">
        <a
          className="research-brand"
          href={scopedRoute("overview", state)}
          aria-label="HospitalScope Access & Resilience Intelligence"
          onClick={close}
        >
          <img
            src={`${import.meta.env.BASE_URL}hospitalscope.svg`}
            alt=""
            width="38"
            height="38"
          />
          <span>HospitalScope</span>
        </a>
        <button
          className="research-menu-button"
          ref={menu}
          type="button"
          aria-expanded={open}
          aria-controls="workspace-navigation"
          aria-label={open ? "Close navigation menu" : "Open navigation menu"}
          onClick={() => (open ? close() : setOpen(true))}
        >
          {open ? <X size={20} /> : <Menu size={20} />}
          <span>Menu</span>
        </button>
        <nav
          id="workspace-navigation"
          ref={navigation}
          aria-label="Main navigation"
          data-open={open}
        >
          {direct.map(([id, label]) => (
            <a
              href={scopedRoute(id, state)}
              key={id}
              aria-current={page === id ? "page" : undefined}
              onClick={close}
            >
              {label}
            </a>
          ))}
          {sections.map(({ title, links }) => (
            <details
              key={title}
              data-active={links.some(([id]) => id === page)}
            >
              <summary
                onClick={(event) => {
                  const own = event.currentTarget.parentElement;
                  for (const other of navigation.current?.querySelectorAll<HTMLDetailsElement>(
                    "details[open]",
                  ) ?? [])
                    if (other !== own) other.open = false;
                }}
              >
                {title} <ChevronDown size={14} aria-hidden="true" />
              </summary>
              <div className="research-nav-disclosure">
                {links.map(([id, label]) => (
                  <a
                    href={
                      title === "Simulations"
                        ? `#${id}`
                        : scopedRoute(id, state)
                    }
                    key={id}
                    aria-current={page === id ? "page" : undefined}
                    onClick={close}
                  >
                    {label}
                  </a>
                ))}
              </div>
            </details>
          ))}
          <a
            className="research-repository"
            href="https://github.com/JustAppTools/hospitalscope"
          >
            <GitFork size={16} aria-hidden="true" /> GitHub
          </a>
        </nav>
      </div>
    </header>
  );
}
