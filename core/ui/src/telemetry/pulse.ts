// The usage reporting that add-on screens can install. ClickNBalance sends nobody usage data, so there is no
// client to load and it stays off.

export interface PulseContext {
  user?: string;
  team?: string;
}

// "cookieless" (default): host derives the anon id at ingest. "client": mints a
// persistent localStorage anon id.
export type PulseAnonymousMode = "cookieless" | "client";

export interface PulseClientOptions {
  host?: string;
  apiKey?: string;
  site?: string;
  enabled?: boolean;
  getContext?: () => PulseContext;
  anonymousMode?: PulseAnonymousMode;
  flushInterval?: number;
  maxQueueSize?: number;
  now?: () => string;
  clientUrl?: string;
}

export interface PulseClient {
  init(): Promise<boolean>;
  setEnabled(enabled: boolean): void;
  capture(event_name: string, app: string, props?: Record<string, any>): void;
  // Distinct id on events (known identity, else anon id); used to alias() pre-signup
  // activity. Optional: an older CDN build may not expose it.
  getDistinctId?(): string;
  flush(): Promise<void> | undefined;
  stop(): void;
}

// Shape returned by the framework's whitelisted boot_config method.
export interface BootConfig {
  enabled?: boolean;
  host?: string;
  key?: string;
  site?: string;
  user?: string;
  team?: string;
  client_url?: string;
  site_age?: number;
}

export async function fetchBootConfig(): Promise<BootConfig> {
  return {};
}

export async function loadPulseClient(_options: PulseClientOptions = {}): Promise<PulseClient | null> {
  return null;
}
