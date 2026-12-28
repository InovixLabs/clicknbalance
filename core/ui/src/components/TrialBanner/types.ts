/** Props for `<TrialBanner>`, which shows nothing. */
export interface TrialBannerProps {
  isSidebarCollapsed?: boolean;
  afterUpgrade?: () => void;
}

/** The hosting details that the banner once read. Kept for add-ons that import the type. */
export interface SiteInfo {
  trial_end_date?: string;
  base_url: string;
  site_name: string;
  plan: { is_trial_plan: boolean };
}
