"use client";

import React, { useState, useEffect, useCallback } from "react";
import Header from "./components/Header";
import HeroShowcase from "./components/HeroShowcase";
import RepositoryAnalyzer from "./components/RepositoryAnalyzer";
import ChatWorkspace from "./components/ChatWorkspace";
import InvestigationView from "./components/InvestigationView";
import SecurityFindings from "./components/SecurityFindings";
import { AppTab, Repository } from "./types";
import { API_BASE_URL, UNAUTHORIZED_EVENT, apiFetch } from "./api";

interface AuthUser {
  login: string;
}

export default function Home() {
  const [activeTab, setActiveTab] = useState<AppTab>("showcase");
  const [repositories, setRepositories] = useState<Repository[]>([]);
  const [selectedRepo, setSelectedRepo] = useState<string>("");
  const [isBackendHealthy, setIsBackendHealthy] = useState<boolean | null>(null);
  const [pendingQuery, setPendingQuery] = useState<string>("");
  const [user, setUser] = useState<AuthUser | null>(null);
  const [authChecked, setAuthChecked] = useState(false);

  const loadUser = useCallback(async () => {
    try {
      const res = await apiFetch(`${API_BASE_URL}/auth/me`, { cache: "no-store" });
      setUser(res.ok ? await res.json() : null);
    } catch {
      setUser(null);
    } finally {
      setAuthChecked(true);
    }
  }, []);

  const signOut = useCallback(async () => {
    try {
      await apiFetch(`${API_BASE_URL}/auth/logout`, { method: "POST" });
    } catch {
      // Treat a failed request as signed out locally; the session expires server side.
    }
    setUser(null);
    setRepositories([]);
    setSelectedRepo("");
  }, []);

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
      const res = await apiFetch(`${API_BASE_URL}/repositories`, {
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
    const onUnauthorized = () => setUser(null);
    window.addEventListener(UNAUTHORIZED_EVENT, onUnauthorized);
    loadUser();
    return () => window.removeEventListener(UNAUTHORIZED_EVENT, onUnauthorized);
  }, [loadUser]);

  useEffect(() => {
    checkHealth();
    if (user) fetchRepositories();

    const interval = setInterval(checkHealth, 15000);
    return () => clearInterval(interval);
  }, [checkHealth, fetchRepositories, user]);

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
        user={user}
        onSignOut={signOut}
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

      {authChecked && !user && (
        <main className="flex-1 flex flex-col items-center justify-center gap-4 px-4 text-center">
          <h1 className="text-lg font-semibold text-slate-100">Sign in to CodeScout</h1>
          <p className="text-sm text-slate-400">
            Your indexed repositories and chats are private to your GitHub account.
          </p>
          <a
            href={`${API_BASE_URL}/auth/github/login`}
            className="px-4 py-2 rounded-lg bg-indigo-500 hover:bg-indigo-400 text-sm font-medium text-white transition-colors"
          >
            Sign in with GitHub
          </a>
        </main>
      )}

      {user && (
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
            userLogin={user.login}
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
      )}
    </div>
  );
}
