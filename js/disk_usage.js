/**
 * Disk Usage module for MunkiReport
 */

var format_disk_usage_size = function(colNumber, row) {
    var col = $('td:eq('+colNumber+')', row),
        sizeInKB = parseInt(col.text(), 10);

    if (!isNaN(sizeInKB) && sizeInKB > 0) {
        // Sizes are stored in KB; fileSize() expects bytes (1000-based)
        col.addClass('text-right').text(fileSize(sizeInKB * 1000, 2));
    } else {
        col.addClass('text-right').text('');
    }
};
