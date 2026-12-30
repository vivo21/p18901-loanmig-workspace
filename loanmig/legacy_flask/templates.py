PAGE = """<!doctype html>
<html lang="zh-CN">
<head><meta charset="utf-8"><title>{{ title }}</title>
<style>body{font-family:system-ui,sans-serif;margin:2rem;background:#f6f4ef;color:#1f2933}
table{border-collapse:collapse;width:100%;background:white}td,th{padding:.5rem;border-bottom:1px solid #ddd;text-align:left}
a{color:#14532d}.muted{color:#667085}</style></head>
<body>
<h1>云栖图书馆 · 旧借阅台</h1>
<p class="muted">Flask 2.3 / Jinja 服务端渲染 / 旧接口契约</p>
{{ content | safe }}
</body></html>"""

BOOKS = """<h2>馆藏书目 {{ total }} 种</h2>
<table><thead><tr><th>书名</th><th>作者</th><th>分类</th><th>可借/馆藏</th></tr></thead>
<tbody>{% for book in books %}<tr>
<td><a href="/books/{{ book.id }}">{{ book.title }}</a></td>
<td>{{ book.author }}</td><td>{{ book.category_name }}</td>
<td>{{ book.available_copies }} / {{ book.total_copies }}</td>
</tr>{% endfor %}</tbody></table>"""

BOOK = """<h2>{{ book.title }}</h2><p>{{ book.author }} · {{ book.publisher }} · {{ book.published_year }}</p>
<p>分类：{{ book.category_name }}；馆藏 {{ book.total_copies }} 册，可借 {{ book.available_copies }} 册。</p>
<p>{{ book.description }}</p><p><a href="/">返回书目</a></p>"""
