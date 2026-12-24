// A5 — Test de charge WebSocket Conversations (k6 >= 0.50).
//
// Scénario : N utilisateurs virtuels se connectent en WebSocket et génèrent un
// trafic réaliste (typing, messages, ping) en maintenant la connexion.
// Objectifs de stabilité (le run échoue si dépassés) :
//   - 0 message perdu : chaque message envoyé est écho-réceptionné par son auteur
//   - p95 de latence d'écho < 250 ms
//   - connexion WS établie (101)
//
// Utilisation :
//   BASE_URL=https://conv.example.org \
//   TOKEN=<jwt-bearer> \
//   CHANNEL_ID=1 DURATION=2m VUS=200 k6 run tools/loadtest/ws_load.js
//
// Le jeton s'obtient via l'API mobile : POST /api/auth/login avec l'en-tête
// X-Client-Type: mobile renvoie un access_token utilisable en Bearer.

import http from 'k6/http';
import ws from 'k6/ws';
import { check, sleep } from 'k6';
import { Counter, Trend } from 'k6/metrics';

const BASE_URL = __ENV.BASE_URL || 'http://127.0.0.1:8005';
const TOKEN = __ENV.TOKEN || '';
const CHANNEL_ID = parseInt(__ENV.CHANNEL_ID || '1', 10);
const DURATION = __ENV.DURATION || '2m';
const VUS = parseInt(__ENV.VUS || '200', 10);

const echoLatency = new Trend('ws_echo_latency_ms', true);
const messagesEchoed = new Counter('ws_messages_echoed');
const messagesMissing = new Counter('ws_messages_missing');

export const options = {
  scenarios: {
    presence_and_chat: {
      executor: 'constant-vus',
      vus: VUS,
      duration: DURATION,
      gracefulStop: '15s',
    },
  },
  thresholds: {
    ws_echo_latency_ms: ['p(95)<250'],
    ws_messages_missing: ['count==0'],
  },
};

export default function () {
  if (!TOKEN) {
    throw new Error("TOKEN manquant : POST /api/auth/login (X-Client-Type: mobile) puis TOKEN=<access_token>.");
  }

  const pending = new Map();
  let echoed = 0;
  let sent = 0;
  let connected = false;

  const res = ws.connect(
    `${BASE_URL.replace(/^http/, 'ws')}/ws`,
    { headers: { Authorization: `Bearer ${TOKEN}` } },
    function (socket) {
      socket.on('open', () => {
        connected = true;
        // Trafic réaliste : un message toutes les 3-7 s, typing avant chaque envoi.
        socket.setInterval(() => {
          const content = `load-${__VU}-${Date.now()}`;
          pending.set(content, Date.now());
          sent += 1;
          socket.send(JSON.stringify({ type: 'typing', channel_id: CHANNEL_ID, typing: true }));
          socket.send(JSON.stringify({ type: 'message', channel_id: CHANNEL_ID, content }));
        }, 3000 + Math.floor(Math.random() * 4000));

        socket.setInterval(() => {
          socket.send(JSON.stringify({ type: 'ping' }));
        }, 25000);
      });

      socket.on('message', (raw) => {
        let data;
        try {
          data = JSON.parse(raw);
        } catch (_) {
          return;
        }
        if (data.type === 'message' && data.message && pending.has(data.message.content)) {
          echoLatency.add(Date.now() - pending.get(data.message.content));
          pending.delete(data.message.content);
          messagesEchoed.add(1);
          echoed += 1;
        }
      });

      socket.on('error', (e) => {
        if (connected) messagesMissing.add(1);
      });
    },
  );

  check(res, { 'WS connecté (101)': (r) => r && r.status === 101 });

  sleep(2);
  // Vérification de livraison : tout message envoyé doit avoir été écho-réceptionné.
  if (sent > echoed) {
    messagesMissing.add(sent - echoed);
  }
}
