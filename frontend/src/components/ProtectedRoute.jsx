// Route guard showing shimmering skeleton placeholders while checking authentication.

import { Navigate } from "react-router-dom";
import { ProfileSkeleton } from "./ui/Skeleton";
import { useAuth } from "../context/AuthContext";

export default function ProtectedRoute({ children, adminOnly = false }) {
  const { user, loading } = useAuth();

  if (loading) {
    return <ProfileSkeleton />;
  }

  if (!user) {
    return <Navigate to="/login" replace />;
  }

  if (adminOnly && !user.is_admin) {
    return <Navigate to="/arena" replace />;
  }

  return children;
}
