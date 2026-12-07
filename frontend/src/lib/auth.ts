/**
 * Lightweight Amazon Cognito OIDC helper.
 *
 * In production, wire this to aws-amplify/auth or oidc-client-ts with PKCE
 * against the Cognito User Pool provisioned by AuthStack.
 */

export interface AuthConfig {
  region: string;
  userPoolId: string;
  clientId: string;
  domain: string;
}

export function getAuthConfig(): AuthConfig {
  return {
    region: import.meta.env.VITE_COGNITO_REGION ?? "us-east-1",
    userPoolId: import.meta.env.VITE_COGNITO_USER_POOL_ID ?? "",
    clientId: import.meta.env.VITE_COGNITO_CLIENT_ID ?? "",
    domain: import.meta.env.VITE_COGNITO_DOMAIN ?? "",
  };
}

export function isCognitoConfigured(): boolean {
  const cfg = getAuthConfig();
  return Boolean(cfg.userPoolId && cfg.clientId && cfg.domain);
}

export function getStoredAccessToken(): string | null {
  return sessionStorage.getItem("agentcore_access_token");
}

export function buildHostedUiLoginUrl(): string | null {
  const cfg = getAuthConfig();
  if (!cfg.domain || !cfg.clientId) return null;
  const redirectUri = encodeURIComponent(window.location.origin);
  return `https://${cfg.domain}.auth.${cfg.region}.amazoncognito.com/login?client_id=${cfg.clientId}&response_type=code&scope=openid+email+profile&redirect_uri=${redirectUri}`;
}
