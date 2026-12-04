import type { Config } from '@react-router/dev/config';

// Pre-rendering is off: prerendered pages lack CSP, HSTS and X-Frame-Options.
export default {
  ssr: true,
  // The edge terminates TLS, so the origin check must accept the public host.
  allowedActionOrigins: ['branchleft.co.uk'],
} satisfies Config;
