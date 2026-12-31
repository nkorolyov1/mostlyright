/* The sheet of `mostlyright audit`: it counts the marks of the reader, writes them to a
   file and loads them from one.

   The page holds what identifies the sheet as data (see `audit.facts`).  A file of marks is
   those data with a mark and a remark in every row, so it can be published as it is:
   whoever draws the same sheet can load it and read the same rows.  The page sends nothing
   anywhere and keeps nothing when it is closed.

   Under Node the file exports its functions, for the tests of the guide. */
var MOSTLYRIGHT_AUDIT = (function () {
  "use strict";

  /* The text of a file of marks: the data of the sheet with the marks of its rows. */
  function written(sheet, marks) {
    var rows = sheet.rows.map(function (row, at) {
      return Object.assign({}, row, { agree: marks[at].agree, remark: marks[at].remark });
    });
    return JSON.stringify(Object.assign({}, sheet, { rows: rows }), null, 1) + "\n";
  }

  /* The marks in the text of a file, or null when it holds none of this sheet.  A mark other
     than "yes" and "no" is no choice of the page, so it sets none there. */
  function read(sheet, text) {
    var given;
    try { given = JSON.parse(text); } catch (error) { return null; }
    var rows = given && given.seed === sheet.seed ? given.rows : null;
    if (!Array.isArray(rows) || rows.length !== sheet.rows.length) { return null; }
    var same = sheet.rows.every(function (row, at) {
      return rows[at] && Object.keys(row).every(function (key) {
        return row[key] === rows[at][key];
      });
    });
    return !same ? null : rows.map(function (row) {
      return {
        agree: row.agree,
        remark: typeof row.remark === "string" ? row.remark : ""
      };
    });
  }

  /* What the page says of the marks. */
  function said(marks, saved) {
    var marked = marks.filter(function (mark) { return mark.agree !== ""; }).length;
    var wrong = marks.filter(function (mark) { return mark.agree === "no"; }).length;
    return marked + " of " + marks.length + " rows marked, " + wrong +
      " of them \u201cNo\u201d." + (saved ? "" : " Not saved yet.");
  }

  function start(page) {
    var sheet = JSON.parse(page.getElementById("sheet").textContent);
    var rows = sheet.rows.map(function (row) { return page.getElementById("row-" + row.row); });
    var status = page.getElementById("said");
    var saved = true;

    function choices(row) { return Array.from(row.querySelectorAll("input[type=radio]")); }
    function remark(row) { return row.querySelector("input[type=text]"); }
    function marks() {
      return rows.map(function (row) {
        var chosen = choices(row).filter(function (choice) { return choice.checked; });
        return {
          agree: chosen.length ? chosen[0].value : "",
          remark: remark(row).value.trim()
        };
      });
    }
    function show() {
      var found = marks();
      found.forEach(function (mark, at) { rows[at].className = "row " + mark.agree; });
      status.textContent = said(found, saved);
    }

    page.addEventListener("input", function (event) {
      if (event.target.id === "load") { return; }
      saved = false;
      show();
    });
    page.getElementById("save").addEventListener("click", function () {
      var file = new Blob([written(sheet, marks())], { type: "application/json" });
      var link = page.createElement("a");
      link.href = URL.createObjectURL(file);
      link.download = "audit-marks.json";
      link.click();
      setTimeout(function () { URL.revokeObjectURL(link.href); }, 60000);
      saved = true;
      show();
    });
    page.getElementById("load").addEventListener("change", function (event) {
      var file = event.target.files[0];
      if (!file) { return; }
      file.text().then(function (text) {
        event.target.value = "";
        var found = read(sheet, text);
        if (found === null) {
          status.textContent = "This file holds no marks of this sheet. Nothing was changed.";
          return;
        }
        if (!saved && !confirm("Replace the marks on this page? They are not saved.")) { return; }
        found.forEach(function (mark, at) {
          choices(rows[at]).forEach(function (choice) {
            choice.checked = choice.value === mark.agree;
          });
          remark(rows[at]).value = mark.remark;
        });
        saved = true;
        show();
      });
    });
    window.addEventListener("beforeunload", function (event) {
      if (!saved) { event.preventDefault(); event.returnValue = ""; }
    });
    show();
  }

  return { written: written, read: read, said: said, start: start };
})();
if (typeof module !== "undefined") { module.exports = MOSTLYRIGHT_AUDIT; }
if (typeof document !== "undefined") { MOSTLYRIGHT_AUDIT.start(document); }
