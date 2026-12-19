// 小云朵工人：发首页、管后台接口、给卡片找图标。
// 链接存在小云朵柜子 KV 里（绑定名 LINKS），换设备打开也在。

const BOOK_SVG = `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64">
<rect x="10" y="38" width="44" height="10" rx="3" fill="#1f3a5f"/>
<rect x="10" y="27" width="44" height="10" rx="3" fill="#2e5a88"/>
<rect x="10" y="16" width="44" height="10" rx="3" fill="#f2b705"/>
<rect x="16" y="16" width="5" height="32" fill="#ffffff" opacity="0.35"/>
</svg>`;

const DEFAULT_LINKS = [
  { id: "google", group: "常用工具", title: "谷歌", url: "https://www.google.com", desc: "搜东西用它" },
  { id: "github", group: "常用工具", title: "小黑猫 GitHub", url: "https://github.com", desc: "找开源好东西" },
  { id: "youtube", group: "常用工具", title: "油管 YouTube", url: "https://www.youtube.com", desc: "看视频教程" },
  { id: "wikipedia", group: "学习收藏", title: "维基百科", url: "https://zh.wikipedia.org", desc: "查知识先翻它" },
  { id: "archive", group: "学习收藏", title: "互联网档案馆", url: "https://archive.org", desc: "老书老电影都在这" },
  { id: "no-icon", group: "学习收藏", title: "没图标测试", url: "https://example.invalid", desc: "抓不到图标应显示书本" },
];

function json(obj, status = 200) {
  return new Response(JSON.stringify(obj), {
    status,
    headers: { "Content-Type": "application/json; charset=utf-8", "Cache-Control": "no-store" },
  });
}

async function loadLinks(env) {
  const raw = await env.LINKS.get("links");
  if (!raw) return DEFAULT_LINKS.map((x) => ({ ...x }));
  try {
    const data = JSON.parse(raw);
    return Array.isArray(data) ? data : [];
  } catch {
    return [];
  }
}

async function saveLinks(env, links) {
  await env.LINKS.put("links", JSON.stringify(links));
}

function cleanLink(raw, id) {
  const title = String(raw?.title || "").trim();
  let url = String(raw?.url || "").trim();
  const group = String(raw?.group || "").trim() || "未分组";
  const desc = String(raw?.desc || "").trim();
  if (!title) throw new Error("标题不能为空");
  if (!url) throw new Error("网址不能为空");
  if (!url.includes("://")) url = "https://" + url;
  const parsed = new URL(url);
  if (!["http:", "https:"].includes(parsed.protocol) || !parsed.host) {
    throw new Error("网址要写对，比如 https://www.google.com");
  }
  return {
    id: id || crypto.randomUUID().slice(0, 12),
    group: group.slice(0, 30),
    title: title.slice(0, 60),
    url: url.slice(0, 500),
    desc: desc.slice(0, 80),
  };
}

async function iconResponse(target) {
  let host = "";
  try { host = new URL(target).host; } catch { /* 网址不对就给书本 */ }
  if (host) {
    for (const path of ["/favicon.ico", "/favicon.png", "/apple-touch-icon.png"]) {
      try {
        const resp = await fetch("https://" + host + path, {
          headers: { "User-Agent": "Mozilla/5.0 nav-test" },
          signal: AbortSignal.timeout(3000),
        });
        const kind = resp.headers.get("content-type") || "";
        if (resp.ok && kind.startsWith("image/")) {
          return new Response(await resp.arrayBuffer(), {
            headers: { "Content-Type": kind, "Cache-Control": "public, max-age=86400" },
          });
        }
      } catch { /* 这一条路不通，换下一条 */ }
    }
  }
  return new Response(BOOK_SVG, {
    headers: { "Content-Type": "image/svg+xml", "Cache-Control": "public, max-age=3600" },
  });
}

export async function handle(request, env) {
    const url = new URL(request.url);
    const path = url.pathname;

    if (path === "/api/icon") {
      return iconResponse(url.searchParams.get("url") || "");
    }

    if (path === "/api/links" && request.method === "GET") {
      return json(await loadLinks(env));
    }

    if (path === "/api/links" && request.method === "POST") {
      try {
        const item = cleanLink(await request.json());
        const links = await loadLinks(env);
        links.push(item);
        await saveLinks(env, links);
        return json(item, 201);
      } catch (err) {
        return json({ error: err.message || "加链接失败" }, 400);
      }
    }

    const match = path.match(/^\/api\/links\/([\w-]+)$/);
    if (match && request.method === "PUT") {
      try {
        const item = cleanLink(await request.json(), match[1]);
        const links = await loadLinks(env);
        const i = links.findIndex((x) => x.id === match[1]);
        if (i < 0) return json({ error: "没找到这条链接" }, 404);
        links[i] = item;
        await saveLinks(env, links);
        return json(item);
      } catch (err) {
        return json({ error: err.message || "改链接失败" }, 400);
      }
    }

    if (match && request.method === "DELETE") {
      const links = await loadLinks(env);
      const kept = links.filter((x) => x.id !== match[1]);
      if (kept.length === links.length) return json({ error: "没找到这条链接" }, 404);
      await saveLinks(env, kept);
      return json({ ok: true });
    }

    if (path.startsWith("/api/")) return json({ error: "路不对" }, 404);

    // 页面文件放静态柜子里，工人把请求递过去拿。
    const asset = await env.ASSETS.fetch(request);
    if (asset.status !== 404) return asset;
    return env.ASSETS.fetch(new URL("/", request.url));
}

export default {
  async fetch(request, env) {
    try {
      return await handle(request, env);
    } catch (err) {
      // 出错把话说清，方便查，不让页面只剩一个500。
      return new Response("出错了：" + (err?.stack || err), { status: 500 });
    }
  },
};
