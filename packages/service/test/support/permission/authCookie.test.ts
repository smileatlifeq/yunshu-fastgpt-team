import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

vi.mock('../../../support/user/session', () => ({ authUserSession: vi.fn() }));
vi.mock('../../../support/openapi/auth', () => ({ authOpenApiKey: vi.fn() }));
vi.mock('../../../support/user/account/cancellation/guard', () => ({ assertCancellation: vi.fn() }));
vi.mock('../../../support/user/team/utils', () => ({ getUserIdByTmbId: vi.fn() }));
vi.mock('../../../env', () => ({ serviceEnv: { AUTH_COOKIE_NAME: 'team_session', AUTH_COOKIE_SECURE: false } }));

describe('deployment auth cookie name', () => {
  beforeEach(() => vi.resetModules());
  afterEach(() => vi.clearAllMocks());

  it('uses the same selected name and protection for creation and deletion', async () => {
    const { TokenName, setCookie, clearCookie } = await vi.importActual<typeof import('../../../support/permission/auth/common')>('../../../support/permission/auth/common');
    const headers: string[] = [];
    const response = { setHeader: (_name: string, value: string) => headers.push(value) };
    setCookie(response as any, 'test-session-token');
    clearCookie(response as any);
    expect(TokenName).toBe('team_session');
    expect(headers[0]).toContain('team_session=test-session-token;');
    expect(headers[1]).toContain('team_session=;');
    for (const value of headers) {
      expect(value).toContain('Path=/');
      expect(value).toContain('HttpOnly');
      expect(value).toContain('SameSite=Strict');
      expect(value).not.toContain('Secure');
    }
    expect(headers[1]).toContain('Max-Age=0');
  });

  it('does not authenticate the old cookie name', async () => {
    const { parseHeaderCert } = await vi.importActual<typeof import('../../../support/permission/auth/common')>('../../../support/permission/auth/common');
    const { authUserSession } = await import('../../../support/user/session');
    await expect(parseHeaderCert({ req: { headers: { cookie: 'fastgpt_token=old' } } as any,
                                  authToken: true })).rejects.toBeDefined();
    expect(authUserSession).not.toHaveBeenCalled();
  });
});
