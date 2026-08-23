'use client';

import React, { createContext, useContext, useEffect, useState } from 'react';
import { getUserId, clearUserId, setUserId as setLocalUserId } from './api';
import { useRouter, usePathname } from 'next/navigation';

interface AuthContextType {
  userId: string | null;
  orgId: string | null;
  projectId: string | null;
  isAuthenticated: boolean;
  isLoading: boolean;
  login: (userId: string, orgId?: string, projectId?: string) => void;
  logout: () => void;
  setOrgId: (orgId: string) => void;
  setProjectId: (projectId: string) => void;
}

const AuthContext = createContext<AuthContextType | undefined>(undefined);

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [userId, setUserId] = useState<string | null>(null);
  const [orgId, setOrgIdState] = useState<string | null>(null);
  const [projectId, setProjectIdState] = useState<string | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const router = useRouter();
  const pathname = usePathname();

  useEffect(() => {
    // Check local storage on mount
    const storedUserId = getUserId();
    const storedOrgId = localStorage.getItem('prism_org_id');
    const storedProjectId = localStorage.getItem('prism_project_id');

    if (storedUserId) {
      setUserId(storedUserId);
    }
    if (storedOrgId) {
      setOrgIdState(storedOrgId);
    }
    if (storedProjectId) {
      setProjectIdState(storedProjectId);
    }
    
    setIsLoading(false);
  }, []);

  useEffect(() => {
    // Protect routes
    if (!isLoading) {
      if (!userId && pathname !== '/auth') {
        router.push('/auth');
      } else if (userId && pathname === '/auth') {
        router.push('/catalog');
      }
    }
  }, [userId, isLoading, pathname, router]);

  const login = (id: string, newOrgId?: string, newProjectId?: string) => {
    setLocalUserId(id);
    setUserId(id);
    
    if (newOrgId) {
      localStorage.setItem('prism_org_id', newOrgId);
      setOrgIdState(newOrgId);
    }
    if (newProjectId) {
      localStorage.setItem('prism_project_id', newProjectId);
      setProjectIdState(newProjectId);
    }
    
    router.push('/catalog');
  };

  const logout = () => {
    clearUserId();
    localStorage.removeItem('prism_org_id');
    localStorage.removeItem('prism_project_id');
    setUserId(null);
    setOrgIdState(null);
    setProjectIdState(null);
    router.push('/auth');
  };

  const setOrgId = (id: string) => {
    localStorage.setItem('prism_org_id', id);
    setOrgIdState(id);
  };

  const setProjectId = (id: string) => {
    localStorage.setItem('prism_project_id', id);
    setProjectIdState(id);
  };

  return (
    <AuthContext.Provider
      value={{
        userId,
        orgId,
        projectId,
        isAuthenticated: !!userId,
        isLoading,
        login,
        logout,
        setOrgId,
        setProjectId
      }}
    >
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  const context = useContext(AuthContext);
  if (context === undefined) {
    throw new Error('useAuth must be used within an AuthProvider');
  }
  return context;
}
