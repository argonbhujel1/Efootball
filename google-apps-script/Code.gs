/**
 * UUCC eFootball + Free Fire Tournament Google Sheets bridge.
 * Add this script from the target spreadsheet: Extensions > Apps Script.
 * Deploy as Web app, execute as Me, access Anyone, then paste the /exec URL
 * into Website Admin > Google Sheets integration.
 */
const TAB_HEADERS = {
  "eFootball Registrations": ["Registration ID", "Name", "Phone", "WhatsApp", "eFootball Game ID", "Payment Proof", "Payment Status", "Group", "Registered At"],
  "Free Fire Registrations": ["Registration ID", "Name", "Phone", "WhatsApp", "Free Fire UID", "Payment Proof", "Payment Status", "Registered At"],
  "Groups & Standings": ["Group", "Rank", "Player", "Game ID", "Played", "Wins", "Draws", "Losses", "Points", "Goals For", "Goals Against", "Goal Difference"],
  "Matches & Results": ["Match ID", "Stage", "Match", "Player 1", "Player 1 Game ID", "Player 2", "Player 2 Game ID", "Score 1", "Score 2", "Winner", "Status"],
  "Tournament Summary": ["Metric", "Value"]
};

function doGet() {
  return ContentService.createTextOutput("UUCC Tournament Sheets bridge is active.");
}

function doPost(e) {
  try {
    const payload = JSON.parse((e && e.postData && e.postData.contents) || "{}");
    const spreadsheet = SpreadsheetApp.getActiveSpreadsheet();
    if (!spreadsheet) throw new Error("This Apps Script must be bound to the tournament Google Sheet.");
    const data = payload.sheets || {};
    Object.keys(TAB_HEADERS).forEach(function(tabName) {
      const headers = TAB_HEADERS[tabName];
      const rows = data[tabName] || [];
      let sheet = spreadsheet.getSheetByName(tabName);
      if (!sheet) sheet = spreadsheet.insertSheet(tabName);
      sheet.clearContents();
      sheet.getRange(1, 1, 1, headers.length).setValues([headers]);
      if (rows.length) {
        const values = rows.map(function(row) {
          return headers.map(function(header) {
            const value = row[header];
            return value === undefined || value === null ? "" : value;
          });
        });
        sheet.getRange(2, 1, values.length, headers.length).setValues(values);
      }
      sheet.setFrozenRows(1);
      sheet.getRange(1, 1, 1, headers.length).setFontWeight("bold");
      sheet.autoResizeColumns(1, headers.length);
    });
    return ContentService
      .createTextOutput(JSON.stringify({ok: true, event: payload.event || "SYNC", updated_at: payload.updated_at || ""}))
      .setMimeType(ContentService.MimeType.JSON);
  } catch (err) {
    return ContentService
      .createTextOutput(JSON.stringify({ok: false, error: String(err)}))
      .setMimeType(ContentService.MimeType.JSON);
  }
}
