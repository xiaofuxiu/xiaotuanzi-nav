// Pages 接口入口：活都交给 worker.js 里同一套 handle 干。
import { handle } from "../../worker.js";

export async function onRequest(context) {
  try {
    return await handle(context.request, context.env);
  } catch (err) {
    return new Response("出错了：" + (err?.stack || err), { status: 500 });
  }
}
