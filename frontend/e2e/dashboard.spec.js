import { expect, test } from '@playwright/test';

const VIEWPORTS = [
  { name: '1920x1080', width: 1920, height: 1080 },
  { name: '1440x900', width: 1440, height: 900 },
  { name: '1366x768', width: 1366, height: 768 },
  { name: '1024x768', width: 1024, height: 768 },
  { name: '768x1024', width: 768, height: 1024 },
  { name: '390x844', width: 390, height: 844 },
  { name: '360x800', width: 360, height: 800 },
];

async function login(page) {
  await page.goto('/');
  await expect(page.getByText('AI ROBOT CONTROL')).toBeVisible();
  await page.getByPlaceholder('admin').fill('admin');
  await page.getByPlaceholder('••••••••').fill('robot-admin-2026');
  await page.getByRole('button', { name: /Sign In to Control Center/i }).click();
  await expect(page.getByText('AI Humanoid Robot Control Center')).toBeVisible({ timeout: 15000 });
}

test.describe('AI Humanoid Robot V2 Full-Stack Browser QA', () => {
  test('loads login, rejects invalid login, logs in, navigates all routes, tests interactions and logout', async ({
    page,
  }) => {
    const consoleErrors = [];
    const pageErrors = [];
    const failedApiCalls = [];

    page.on('console', (msg) => {
      if (msg.type() === 'error') consoleErrors.push(msg.text());
    });
    page.on('pageerror', (err) => pageErrors.push(err.message));
    page.on('response', (resp) => {
      const url = resp.url();
      if (url.includes('/api/') && !url.includes('/api/auth/login') && resp.status() >= 400) {
        failedApiCalls.push(`${resp.status()} ${url}`);
      }
    });

    // 1. Invalid login shows clear error
    await page.goto('/');
    await page.getByPlaceholder('admin').fill('admin');
    await page.getByPlaceholder('••••••••').fill('wrong-password');
    await page.getByRole('button', { name: /Sign In to Control Center/i }).click();
    await expect(page.getByText(/Incorrect username or password/i)).toBeVisible();
    // Reset consoleErrors after intentional negative login 401 check
    consoleErrors.length = 0;

    // 2. Valid login succeeds with no failed API calls
    await page.getByPlaceholder('••••••••').fill('robot-admin-2026');
    await page.getByRole('button', { name: /Sign In to Control Center/i }).click();
    await expect(page.getByText('AI Humanoid Robot Control Center')).toBeVisible({ timeout: 15000 });

    // 3. Test Dark -> Light -> Reload theme persistence -> Dark
    const html = page.locator('html');
    await expect(html).toHaveClass(/dark/);
    await page.getByTitle(/Switch to light mode/i).click();
    await expect(html).not.toHaveClass(/dark/);
    await page.reload();
    await expect(page.getByText('AI Humanoid Robot Control Center')).toBeVisible();
    await expect(html).not.toHaveClass(/dark/);
    await page.getByTitle(/Switch to dark mode/i).click();
    await expect(html).toHaveClass(/dark/);

    // 4. Test Register Device modal (real API)
    await page.getByRole('button', { name: /Register Device/i }).click();
    const uniqueId = `e2e-esp32-${Date.now().toString().slice(-5)}`;
    await page.getByPlaceholder('esp32-robot-01').fill(uniqueId);
    await page.getByRole('button', { name: /Register & Generate Token/i }).click();
    await expect(page.getByText('Device Registered!')).toBeVisible({ timeout: 10000 });
    await expect(page.locator('code')).toContainText('ahr_dev_');
    await page.getByRole('button', { name: 'Done' }).click();

    // 5. Navigate through all sidebar pages + test back/forward
    const navSteps = [
      ['Devices', 'Robot Controllers & Simulators'],
      ['Live Console', 'USER INPUT'],
      ['Conversations', 'Sessions'],
      ['Audio Logs', 'Audio Transmission & Playback Records'],
      ['Analytics', '24-Hour Voice Requests & AI Responses'],
      ['Settings', 'Robot Personality System Prompt'],
    ];

    for (const [linkText, expectedContent] of navSteps) {
      await page.getByRole('link', { name: linkText, exact: true }).click();
      await expect(page.getByText(expectedContent).first()).toBeVisible({ timeout: 10000 });
    }

    // Test Settings Gemini connection button (real backend call)
    await page.getByRole('button', { name: /Test Gemini Connection/i }).click();
    await expect(page.getByText(/Connected:/i)).toBeVisible({ timeout: 20000 });

    // Test browser back/forward + reload
    await page.goBack();
    await expect(page.getByText('24-Hour Voice Requests & AI Responses')).toBeVisible();
    await page.goForward();
    await expect(page.getByText('Robot Personality System Prompt')).toBeVisible();
    await page.reload();
    await expect(page.getByText('Robot Personality System Prompt')).toBeVisible();

    // Test notifications popover & click-outside close
    await page.getByTitle('Notifications').click();
    await expect(page.getByText('Real-Time Alerts')).toBeVisible();
    await page.mouse.click(10, 10);
    await expect(page.getByText('Real-Time Alerts')).not.toBeVisible();

    // Test Logout
    await page.getByRole('button', { name: /Logout/i }).click();
    await expect(page.getByRole('button', { name: /Sign In to Control Center/i })).toBeVisible();

    expect(consoleErrors).toEqual([]);
    expect(pageErrors).toEqual([]);
    expect(failedApiCalls).toEqual([]);
  });

  test('responsive layout check across all 7 desktop, tablet, and mobile viewports', async ({
    page,
  }) => {
    await login(page);

    for (const vp of VIEWPORTS) {
      await page.setViewportSize({ width: vp.width, height: vp.height });
      await page.goto('/');
      await expect(page.getByText('AI Humanoid Robot Control Center')).toBeVisible();

      const overflow = await page.evaluate(() => ({
        scrollWidth: document.documentElement.scrollWidth,
        clientWidth: document.documentElement.clientWidth,
      }));
      expect(
        overflow.scrollWidth,
        `Horizontal overflow detected at ${vp.name}`
      ).toBeLessThanOrEqual(overflow.clientWidth + 1);

      if (vp.width < 1024) {
        // Mobile drawer button should be visible and open sidebar cleanly
        const menuBtn = page.locator('header button').first();
        await menuBtn.click();
        await expect(page.getByRole('link', { name: 'Live Console', exact: true })).toBeVisible();
        await page.keyboard.press('Escape');
      }
    }
  });

  test('real-time WebSocket updates Live Console and Simulator label without page refresh', async ({
    page,
    request,
  }) => {
    await login(page);
    await page.getByRole('link', { name: 'Live Console', exact: true }).click();
    await expect(page.getByText('USER INPUT')).toBeVisible();

    // Login via API to register a clearly-labeled simulator device
    const loginResp = await request.post('http://127.0.0.1:8000/api/auth/login', {
      data: { username: 'admin', password: 'robot-admin-2026' },
    });
    const { access_token } = await loginResp.json();

    const simId = `pw-sim-${Date.now().toString().slice(-5)}`;
    const regResp = await request.post('http://127.0.0.1:8000/api/devices/register', {
      headers: { Authorization: `Bearer ${access_token}` },
      data: {
        device_id: simId,
        device_name: 'Playwright Live Simulator',
        device_type: 'simulator',
        rotate_token: true,
      },
    });
    const { api_token } = await regResp.json();

    // Connect simulated device via Node 24 native WebSocket while Chromium watches /console
    const promptPhrase = `Playwright live probe ${Date.now()}`;
    await new Promise((resolve, reject) => {
      const ws = new WebSocket(`ws://127.0.0.1:8000/ws/device/${simId}?token=${encodeURIComponent(api_token)}`);
      let responseId = null;
      const timer = setTimeout(() => {
        ws.close();
        reject(new Error('Timed out waiting for live WebSocket turn'));
      }, 30000);

      ws.onmessage = (evt) => {
        if (typeof evt.data !== 'string') return;
        const msg = JSON.parse(evt.data);
        if (msg.type === 'auth_ok') {
          ws.send(JSON.stringify({ type: 'text_input', session_id: `${simId}-s1`, text: promptPhrase }));
        } else if (msg.type === 'tts_start') {
          responseId = msg.response_id;
          ws.send(JSON.stringify({ type: 'playback_status', response_id: responseId, status: 'received' }));
        } else if (msg.type === 'tts_end') {
          ws.send(JSON.stringify({ type: 'playback_status', response_id: responseId, status: 'completed' }));
        } else if (msg.type === 'resume_listening') {
          clearTimeout(timer);
          ws.close();
          resolve();
        }
      };
      ws.onerror = (err) => {
        clearTimeout(timer);
        reject(err);
      };
    });

    // Verify Live Console updated WITHOUT any page.reload()
    await expect(page.getByText(promptPhrase, { exact: true })).toBeVisible({ timeout: 10000 });
    await expect(page.getByText(`User: ${promptPhrase}`)).toBeVisible({ timeout: 10000 });
    await expect(page.getByText('Playback: PLAYED').first()).toBeVisible({ timeout: 10000 });

    // Verify Devices page clearly labels simulator vs hardware
    await page.getByRole('link', { name: 'Devices', exact: true }).click();
    await expect(page).toHaveURL(/\/devices$/);
    await expect(page.getByText('Robot Controllers & Simulators')).toBeVisible();
    await expect(page.getByText(simId, { exact: true }).first()).toBeVisible();
    await expect(page.getByText('SIMULATOR').first()).toBeVisible();
  });
});
