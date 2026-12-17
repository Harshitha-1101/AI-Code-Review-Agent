import React, { useEffect, useState } from "react";
import Layout from "./components/Layout";
import CodingStandards from "./pages/CodingStandards";
import Dashboard from "./pages/Dashboard";
import NewReview from "./pages/NewReview";
import ReviewHistory from "./pages/ReviewHistory";
import ReviewResults from "./pages/ReviewResults";
import TeamMemory from "./pages/TeamMemory";
import { api } from "./services/api";

export default function App() {
  const [activePage, setActivePage] = useState("dashboard");
  const [teamId, setTeamId] = useState("default-team");
  const [selectedReviewId, setSelectedReviewId] = useState(null);
  const [latestReview, setLatestReview] = useState(null);
  const [health, setHealth] = useState(null);

  useEffect(() => {
    const cleanTeam = teamId.trim() || "default-team";
    api
      .getHealth(cleanTeam)
      .then(setHealth)
      .catch(() => setHealth(null));
  }, [teamId, activePage]);

  const openReview = (reviewId) => {
    setSelectedReviewId(reviewId);
    setLatestReview(null);
    setActivePage("results");
  };

  const handleReviewCreated = (review) => {
    setLatestReview(review);
    setSelectedReviewId(review.id);
    setActivePage("results");
  };

  const normalizedTeam = teamId.trim() || "default-team";

  return (
    <Layout
      activePage={activePage === "results" ? "history" : activePage}
      onNavigate={setActivePage}
      teamId={teamId}
      onTeamChange={setTeamId}
      health={health}
    >
      {activePage === "dashboard" && (
        <Dashboard teamId={normalizedTeam} onNavigate={setActivePage} onOpenReview={openReview} />
      )}
      {activePage === "new-review" && (
        <NewReview teamId={normalizedTeam} onReviewCreated={handleReviewCreated} />
      )}
      {activePage === "results" && (
        <ReviewResults
          reviewId={selectedReviewId}
          initialReview={latestReview}
          onNavigate={setActivePage}
        />
      )}
      {activePage === "history" && (
        <ReviewHistory teamId={normalizedTeam} onOpenReview={openReview} onNavigate={setActivePage} />
      )}
      {activePage === "memory" && <TeamMemory teamId={normalizedTeam} />}
      {activePage === "standards" && <CodingStandards teamId={normalizedTeam} />}
    </Layout>
  );
}
