# Copies title, description and cover from _data/recordings.yml onto each
# recording page, so link previews (Open Graph / jekyll-seo-tag) show the real
# Russian title, author and cover instead of the file name.
Jekyll::Hooks.register :site, :pre_render do |site|
  recordings = site.data.dig("recordings", "recordings") || []
  by_id = recordings.each_with_object({}) { |r, h| h[r["id"]] = r }
  type_labels = {
    "book" => "Аудиокнига",
    "book_excerpt" => "Отрывок из книги",
    "article" => "Статья",
    "art" => "Художественный текст",
    "history" => "Исторический источник"
  }

  site.collections["recordings"]&.docs&.each do |doc|
    entry = by_id[doc.data["recording_id"]]
    next unless entry

    title = entry["author"] ? "#{entry["title"]} — #{entry["author"]}" : entry["title"]
    doc.data["title"] = title
    label = type_labels.fetch(entry["type"], "Запись")
    doc.data["description"] ||= "#{label}. Озвучка «Дилетантской озвучки» — слушайте на сайте, в Telegram и на подкаст-платформах."
    doc.data["image"] ||= entry["cover"] if entry["cover"]
  end
end
