"use client";

import React, { useEffect, useRef, useState } from "react";
import {
  ChevronDown,
  PlusCircle,
  Layers,
  LayoutDashboard,
  MessageSquareCode,
  Bug,
  Database,
  Check,
  ShieldAlert,
} from "lucide-react";
import { BrandSquircleIcon } from "./Icons";
import { AppTab, Repository } from "../types";

interface HeaderProps {
  repositories: Repository[];
  selectedRepo: string;
  onSelectRepo: (repo: string) => void;
  isBackendHealthy: boolean | null;
  onOpenAnalyzer: () => void;
  activeTab: AppTab;
  onTabChange: (tab: AppTab) => void;
  user: { login: string } | null;
  onSignOut: () => void;
}

const TABS: { id: AppTab; label: string; icon: React.ElementType }[] = [
  { id: "showcase", label: "Overview", icon: LayoutDashboard },
  { id: "chat", label: "Explorer", icon: MessageSquareCode },
  { id: "investigate", label: "Investigate", icon: Bug },
  { id: "analyzer", label: "Repositories", icon: Database },
  { id: "security", label: "Findings", icon: ShieldAlert },
];

export default function Header({
  repositories,
  selectedRepo,
  onSelectRepo,
  isBackendHealthy,
  onOpenAnalyzer,
  activeTab,
  onTabChange,
  user,
  onSignOut,
}: HeaderProps) {
  const [dropdownOpen, setDropdownOpen] = useState(false);
  const dropdownRef = useRef<HTMLDivElement>(null);

  // Close the repo picker on outside click or Escape
  useEffect(() => {
    if (!dropdownOpen) return;
    const onClick = (e: MouseEvent) => {
      if (dropdownRef.current && !dropdownRef.current.contains(e.target as Node)) {
        setDropdownOpen(false);
      }
    };
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") setDropdownOpen(false);
    };
    document.addEventListener("mousedown", onClick);
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("mousedown", onClick);
      document.removeEventListener("keydown", onKey);
    };
  }, [dropdownOpen]);

  return (
    <header className="sticky top-0 z-40 w-full border-b border-[#1c212b] bg-[#0a0c10]/85 backdrop-blur-md">
      <div className="max-w-[1400px] mx-auto h-14 px-3 sm:px-5 flex items-center justify-between gap-3">
        {/* Brand */}
        <button
          onClick={() => onTabChange("showcase")}
          className="flex items-center gap-2.5 shrink-0 cursor-pointer"
          title="Overview"
        >
          <div className="w-8 h-8 rounded-lg bg-gradient-to-br from-indigo-500 to-cyan-500 flex items-center justify-center shadow-md shadow-indigo-500/20">
            <BrandSquircleIcon className="w-5 h-5 text-white" />
          </div>
          <span className="hidden sm:block font-semibold tracking-tight text-slate-100">
            CodeScout
          </span>
        </button>

        {/* Primary navigation */}
        <nav
          aria-label="Primary"
          className="flex items-center gap-1 p-1 rounded-lg bg-[#0f1218] border border-[#1c212b]"
        >
          {TABS.map(({ id, label, icon: Icon }) => {
            const active = activeTab === id;
            return (
              <button
                key={id}
                onClick={() => onTabChange(id)}
                aria-current={active ? "page" : undefined}
                className={`flex items-center gap-1.5 px-2.5 sm:px-3 py-1.5 rounded-md text-xs font-medium transition-colors cursor-pointer ${
                  active
                    ? "bg-[#1c212b] text-slate-100"
                    : "text-slate-400 hover:text-slate-200"
                }`}
              >
                <Icon className={`w-3.5 h-3.5 ${active ? "text-cyan-400" : ""}`} />
                <span className="hidden sm:inline">{label}</span>
              </button>
            );
          })}
        </nav>

        {/* Repo picker + API status */}
        <div className="flex items-center gap-2 shrink-0">
          <div className="relative" ref={dropdownRef}>
            <button
              onClick={() => setDropdownOpen((o) => !o)}
              aria-haspopup="listbox"
              aria-expanded={dropdownOpen}
              className="flex items-center gap-2 px-2.5 py-1.5 rounded-lg bg-[#0f1218] border border-[#1c212b] hover:border-[#2a313d] text-xs text-slate-300 transition-colors cursor-pointer"
              title="Select active repository"
            >
              <Layers className="w-3.5 h-3.5 text-indigo-400 shrink-0" />
              <span className="font-mono max-w-[110px] sm:max-w-[180px] truncate">
                {selectedRepo || "Select repository"}
              </span>
              <ChevronDown className="w-3 h-3 text-slate-500" />
            </button>

            {dropdownOpen && (
              <div
                role="listbox"
                className="absolute right-0 mt-2 w-72 rounded-xl bg-[#0f1218] border border-[#2a313d] shadow-2xl p-1.5 z-50 animate-in"
              >
                <div className="px-2.5 py-1.5 text-[10px] font-semibold text-slate-500 uppercase tracking-wider flex items-center justify-between">
                  <span>Indexed repositories</span>
                  <span className="font-mono">{repositories.length}</span>
                </div>
                <div className="max-h-60 overflow-y-auto">
                  {repositories.length === 0 ? (
                    <div className="px-3 py-4 text-xs text-slate-500 text-center">
                      Nothing indexed yet.
                    </div>
                  ) : (
                    repositories.map((repo) => {
                      const isSelected = selectedRepo === repo.repository;
                      return (
                        <button
                          key={repo.repository}
                          role="option"
                          aria-selected={isSelected}
                          onClick={() => {
                            onSelectRepo(repo.repository);
                            setDropdownOpen(false);
                          }}
                          className={`w-full flex items-center justify-between gap-2 px-2.5 py-2 text-left rounded-lg text-xs transition-colors cursor-pointer ${
                            isSelected
                              ? "bg-indigo-500/10 text-slate-100"
                              : "text-slate-300 hover:bg-[#1c212b]"
                          }`}
                        >
                          <span className="flex items-center gap-2 min-w-0">
                            {isSelected ? (
                              <Check className="w-3.5 h-3.5 text-cyan-400 shrink-0" />
                            ) : (
                              <span className="w-3.5 shrink-0" />
                            )}
                            <span className="font-mono truncate">{repo.repository}</span>
                          </span>
                          <span className="text-[10px] text-slate-500 font-mono shrink-0">
                            {repo.total_files} files
                          </span>
                        </button>
                      );
                    })
                  )}
                </div>
                <div className="pt-1.5 mt-1 border-t border-[#1c212b]">
                  <button
                    onClick={() => {
                      setDropdownOpen(false);
                      onOpenAnalyzer();
                    }}
                    className="w-full flex items-center justify-center gap-1.5 px-3 py-2 rounded-lg text-xs text-indigo-300 hover:bg-indigo-500/10 font-medium transition-colors cursor-pointer"
                  >
                    <PlusCircle className="w-3.5 h-3.5" />
                    <span>Index a repository</span>
                  </button>
                </div>
              </div>
            )}
          </div>

          <div
            className="hidden md:flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg bg-[#0f1218] border border-[#1c212b] text-[11px]"
            title={isBackendHealthy ? "Backend API reachable" : "Backend API unreachable"}
          >
            {isBackendHealthy ? (
              <>
                <span className="w-1.5 h-1.5 rounded-full bg-emerald-400" />
                <span className="text-slate-400">API online</span>
              </>
            ) : isBackendHealthy === false ? (
              <>
                <span className="w-1.5 h-1.5 rounded-full bg-rose-500" />
                <span className="text-rose-400">API offline</span>
              </>
            ) : (
              <>
                <span className="w-1.5 h-1.5 rounded-full bg-amber-400 animate-pulse" />
                <span className="text-slate-500">Connecting</span>
              </>
            )}
          </div>

          {user && (
            <div className="flex items-center gap-2 text-xs">
              <span className="hidden sm:inline font-mono text-slate-300">{user.login}</span>
              <button
                onClick={onSignOut}
                className="px-2.5 py-1.5 rounded-lg bg-[#0f1218] border border-[#1c212b] hover:border-[#2a313d] text-slate-300 transition-colors cursor-pointer"
              >
                Sign out
              </button>
            </div>
          )}
        </div>
      </div>
    </header>
  );
}
