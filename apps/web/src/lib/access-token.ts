// Holds the access token (the 15-minute login pass) while the page is open.
//
// It lives only in this variable, in memory (NFR-SEC-02). It is never put in localStorage
// or a cookie, because a script injected into the page could read those. When the user
// reloads the page the token is gone, and the refresh token cookie gets a new one (PR 12).

let accessToken: string | null = null

export function getAccessToken(): string | null {
  return accessToken
}

export function setAccessToken(token: string | null) {
  accessToken = token
}
