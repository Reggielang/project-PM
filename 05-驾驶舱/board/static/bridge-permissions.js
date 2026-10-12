/* 九个业务页只显示服务端给出的最终页面；权限管理入口只给 Admin。 */
(function () {
  'use strict';
  document.addEventListener('DOMContentLoaded', function () {
    var boot = ((window.__BRIDGE__ || {}).bootstrap || {});
    var allowed = Array.isArray(boot.allowedPages) ? boot.allowedPages : null;
    var nav = document.getElementById('nav');
    if (!nav || !window.NAV || !window.S || !window.render) return;

    if (allowed) {
      window.NAV = window.NAV.filter(function (item) { return allowed.indexOf(item.k) >= 0; });
      var first = window.NAV.length ? window.NAV[0].k : '';
      var target = (window.__PMB__ || {}).targetPage || window.S.page;
      if (allowed.indexOf(target) < 0 || !window.NAV.some(function (item) { return item.k === target; })) {
        target = first;
      }
      nav.innerHTML = window.NAV.map(function (item) {
        return '<div class="nv" data-k="' + item.k + '"><i>' + item.i + '</i>' + item.t + '</div>';
      }).join('');
      Array.prototype.forEach.call(nav.querySelectorAll('.nv'), function (item) {
        item.onclick = function () {
          window.S.page = item.dataset.k;
          window.render();
          window.scrollTo(0, 0);
        };
      });
      var nativeRender = window.render;
      window.render = function () {
        if (allowed.indexOf(window.S.page) < 0) window.S.page = first;
        if (!window.S.page) return;
        return nativeRender.apply(this, arguments);
      };
      window.S.page = target;
    }

    if (boot.role === 'Admin' && !document.getElementById('admin-permissions-link')) {
      var link = document.createElement('a');
      link.id = 'admin-permissions-link';
      link.className = 'nv';
      link.href = '/admin/permissions';
      link.style.display = 'block';
      link.style.color = 'inherit';
      link.style.textDecoration = 'none';
      link.innerHTML = '<i>☷</i>权限管理';
      nav.parentNode.insertBefore(link, nav.nextSibling);
    }
    try {
      if (allowed && window.S.page) window.render();
    } finally {
      document.documentElement.style.visibility = '';
    }
  });
})();
