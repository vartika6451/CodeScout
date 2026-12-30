"use client";

import React, { useState, useEffect, useCallback } from "react";
import Header from "./components/Header";
import HeroShowcase from "./components/HeroShowcase";
import RepositoryAnalyzer from "./components/RepositoryAnalyzer";
import ChatWorkspace from "./components/ChatWorkspace";
import InvestigationView from "./components/InvestigationView";
import SecurityFindings from "./components/SecurityFindings";
import { AppTab, Repository } from "./types";

const API_BASE_URL =
  process.env.NEXT_PUBLIC_API_BASE_URL || "http://127.0.0.1:8000";

export default function Home() {
  const [activeTab, setActiveTab] = useState<AppTab>("showcase");
  const [repositories, setRepositories] = useState<Repository[]>([]);
  const [selectedRepo, setSelectedRepo] = useState<string>("");
  const [isBackendHealthy, setIsBackendHealthy] = useState<boolean | null>(null);
  const [pendingQuery, setPendingQuery] = useState<string>("");

  const checkHealth = useCallback(async () => {
    try {
      const res = await fetch(`${API_BASE_URL}/health`, { cache: "no-store" });
      setIsBackendHealthy(res.ok);
    } catch {
      setIsBackendHealthy(false);
    }
  }, []);

  const fetchRepositories = useCallback(async () => {
    try {
      const res = await fetch(`${API_BASE_URL}/repositories`, {
        cache: "no-store",
      });
      if (res.ok) {
        const data = await res.json();
        const repos: Repository[] = data.repositories || [];
        setRepositories(repos);

        // Keep the current selection if it still exists, else default to the first repo
        setSelectedRepo((curr) => {
          if (curr && repos.some((r) => r.repository === curr)) {
            return curr;
          }
          return repos.length > 0 ? repos[0].repository : "";
        });
      }
    } catch (err) {
      console.warn("Could not fetch repositories:", err);
    }
  }, []);

  useEffect(() => {
    checkHealth();
    fetchRepositories();

    const interval = setInterval(checkHealth, 15000);
    return () => clearInterval(interval);
  }, [checkHealth, fetchRepositories]);

  const handleAnalysisSuccess = (repoName: string) => {
    setSelectedRepo(repoName);
    fetchRepositories();
    setActiveTab("chat");
  };

  const handleExploreChat = (initialQuery?: string) => {
    if (initialQuery) {
      setPendingQuery(initialQuery);
    }
    setActiveTab("chat");
  };

  return (
    <div className="app-canvas min-h-screen w-full flex flex-col">
      <Header
        repositories={repositories}
        selectedRepo={selectedRepo}
        onSelectRepo={setSelectedRepo}
        isBackendHealthy={isBackendHealthy}
        onOpenAnalyzer={() => setActiveTab("analyzer")}
        activeTab={activeTab}
        onTabChange={setActiveTab}
      />

      {isBackendHealthy === false && (
        <div
          role="alert"
          className="border-b border-rose-500/20 bg-rose-950/30 px-4 py-2 text-center text-xs text-rose-300"
        >
          Cannot reach the backend at{" "}
          <code className="font-mono text-rose-200">{API_BASE_URL}</code>. Start it with{" "}
          <code className="font-mono text-rose-200">uvicorn app.main:app --port 8000</code> from{" "}
          <code className="font-mono text-rose-200">backend/</code>.
        </div>
      )}

      <main className="flex-1 flex flex-col">
        {activeTab === "showcase" && (
          <HeroShowcase
            onStartAnalysis={() => setActiveTab("analyzer")}
            onExploreChat={handleExploreChat}
            onSelectRepo={setSelectedRepo}
            selectedRepo={selectedRepo}
            repositories={repositories}
          />
        )}

        {activeTab === "chat" && (
          <ChatWorkspace
            apiBaseUrl={API_BASE_URL}
            selectedRepo={selectedRepo}
            repositories={repositories}
            onOpenAnalyzer={() => setActiveTab("analyzer")}
            initialQuery={pendingQuery}
          />
        )}

        {activeTab === "investigate" && (
          <InvestigationView
            apiBaseUrl={API_BASE_URL}
            selectedRepo={selectedRepo}
            onOpenAnalyzer={() => setActiveTab("analyzer")}
          />
        )}

        {activeTab === "analyzer" && (
          <RepositoryAnalyzer
            apiBaseUrl={API_BASE_URL}
            repositories={repositories}
            onAnalysisSuccess={handleAnalysisSuccess}
            onSelectRepo={(repo) => {
              setSelectedRepo(repo);
              setActiveTab("chat");
            }}
            onRefreshRepositories={fetchRepositories}
          />
        )}

        {activeTab === "security" && (
          <SecurityFindings apiBaseUrl={API_BASE_URL} selectedRepo={selectedRepo} />
        )}
      </main>
    </div>
  );
}
