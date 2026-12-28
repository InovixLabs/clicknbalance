/** Props for `<SignupBanner>`, which shows nothing. */
export interface SignupBannerProps {
  isSidebarCollapsed?: boolean;
  appName?: string;
  redirectURL?: string;
  afterSignup?: () => void;
}
