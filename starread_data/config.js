// 微笑伴读（SmileRead）远程资源部署配置
// 1. 本地双击 index.html（file://）、本地预览或安卓 APK（appassets.androidplatform.net）时，默认读取本地内置资源
// 2. 线上网页端通过中国大陆直连镜像池加速加载音频与书库封面，失败自动顺延下一节点
window.STARREAD_CONFIG = {
  // 按中国大陆直连实测速度与 Range 稳定性排序的音频镜像列表（失败或超时自动顺延下一节点）
  audioBaseUrls: [
    'https://fastly.jsdelivr.net/gh/yzyq5452/smile-read-audio@main',
    'https://cdn.jsdmirror.com/gh/yzyq5452/smile-read-audio@main',
    'https://v6.gh-proxy.org/https://raw.githubusercontent.com/yzyq5452/smile-read-audio/main',
    'https://gh-proxy.org/https://raw.githubusercontent.com/yzyq5452/smile-read-audio/main',
    'https://gh-proxy.com/https://raw.githubusercontent.com/yzyq5452/smile-read-audio/main',
    'https://hk.gh-proxy.com/https://raw.githubusercontent.com/yzyq5452/smile-read-audio/main',
    'https://yzyq5452.github.io/smile-read-audio',
  ],
  // 书库封面图 CDN 镜像列表（仅线上网页端生效；优先同源直连，失败自动顺延 CDN；本地与安卓 APK 直接走内置本地封面）
  coverBaseUrls: [
    './starread_data/covers',
    'https://cdn.jsdmirror.com/gh/yzyq5452/smile-read@main/starread_data/covers',
    'https://fastly.jsdelivr.net/gh/yzyq5452/smile-read@main/starread_data/covers',
  ],
  // 偏旁笔画等按需数据脚本镜像列表（优先同源，失败自动顺延 CDN）
  dataBaseUrls: [
    './starread_data',
    'https://cdn.jsdmirror.com/gh/yzyq5452/smile-read@main/starread_data',
    'https://fastly.jsdelivr.net/gh/yzyq5452/smile-read@main/starread_data',
  ],
  // 兼容旧版配置字段（保留作为最终兜底）
  audioBaseUrl: 'https://yzyq5452.github.io/smile-read-audio',
  // 如需在本地 localhost 测试远程资源，可临时改为 true
  preferRemoteOnLocal: false,
};
