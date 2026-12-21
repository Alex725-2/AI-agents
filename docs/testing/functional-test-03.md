# Функциональное испытание №3 — автономное демо и GitHub Pages

**Итог — PASS.** Команда расширила существующий TaskFlow и автоматически опубликовала автономное демо. [Исходный код](https://github.com/Alex725-2/TaskFlow/tree/83212dd) · [Публичное демо](https://alex725-2.github.io/TaskFlow/).

## Участники и изменение архитектуры

Работали Team Lead и шесть специалистов. Solution Architect согласовал контракт `TaskRepository`, Frontend Developer реализовал браузерный репозиторий и выбор режима, DevOps Engineer настроил Pages, QA Engineer подготовил автоматические и браузерные сценарии, Code Reviewer провёл независимое ревью и повторную проверку, Technical Writer обновил инструкции. Team Lead координировал интеграцию и публикацию.

Оба режима используют общую React-доску. API Mode сохранил HTTP API, EF Core и SQLite. Demo Mode использует `localStorage`, отдельную сборку Vite под `/TaskFlow/` и команды восстановления стартовых данных. Успешные сборки и проверки обоих режимов подтвердили сохранение существующих сценариев в испытанном объёме. [Архитектура TaskFlow](https://github.com/Alex725-2/TaskFlow/blob/83212dd/docs/architecture.md).

## Подтверждённые результаты

| Проверка | Результат |
|---|---|
| Автоматические тесты | **26 прошли** — 12 xUnit и 14 Vitest, из которых 9 новых сценариев хранения. |
| Независимое повторное ревью | Подтвердило исправление двух дефектов. Интерфейс показывает причину ошибки хранилища, а репозиторий проверяет дату до записи. |
| Автоматическая публикация | Workflow после успешных задач Backend и Frontend публикует только Demo Mode. [Успешный прогон GitHub Actions](https://github.com/Alex725-2/TaskFlow/actions/runs/50839375302). |
| Playwright | Локально проверены оба режима. На публичной версии проверены загрузка ресурсов, перетаскивание, фильтры, статистика и сохранение данных после перезапуска Edge с тем же профилем. |
| Сеть в Demo Mode | Браузерная проверка не зафиксировала обращений к Backend. Отдельная проверка API Mode подтверждает реальные запросы к `/api/tasks`. |

Срез испытания составили коммиты [`96d6c29`](https://github.com/Alex725-2/TaskFlow/commit/96d6c29) с Demo Mode, [`ac55da5`](https://github.com/Alex725-2/TaskFlow/commit/ac55da5) с публикацией Pages и [`83212dd`](https://github.com/Alex725-2/TaskFlow/commit/83212dd) с документацией. Источники результатов — [отчёт о разработке](https://github.com/Alex725-2/TaskFlow/blob/83212dd/docs/development-report.md), [план проверок](https://github.com/Alex725-2/TaskFlow/blob/83212dd/docs/test-plan.md), [workflow](https://github.com/Alex725-2/TaskFlow/blob/83212dd/.github/workflows/ci.yml), локальный журнал испытания и пользовательское подтверждение. Автоматические и браузерные тесты для этой записи повторно не запускались.
