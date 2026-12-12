<div id="disk-usage-tab"></div>

<div id="lister" style="font-size: large; float: right;">
    <a href="/show/listing/disk_usage/disk_usage" title="List">
        <i class="btn btn-default tab-btn fa fa-list-alt"></i>
    </a>
</div>
<h2><i class="fa fa-pie-chart"></i> <span data-i18n="disk_usage.clienttab"></span></h2>

<div class="row">
    <div class="col-md-12">
        <div id="last-updated" class="text-muted">
            <i class="fa fa-clock-o"></i> <span data-i18n="disk_usage.last_updated"></span>: <span id="timestamp-value">-</span>
        </div>
    </div>
</div>

<div class="row mt-4">
    <div class="col-md-4">
        <h4 data-i18n="disk_usage.applications_directory"></h4>
        <div id="applications-container" class="tree-container" style="height: 500px; overflow: auto; border: 1px solid #ccc; padding: 10px;"></div>
    </div>
    <div class="col-md-4">
        <h4 data-i18n="disk_usage.library_directory"></h4>
        <div id="library-container" class="tree-container" style="height: 500px; overflow: auto; border: 1px solid #ccc; padding: 10px;"></div>
    </div>
    <div class="col-md-4">
        <h4 data-i18n="disk_usage.users_directory"></h4>
        <div id="users-container" class="tree-container" style="height: 500px; overflow: auto; border: 1px solid #ccc; padding: 10px;"></div>
    </div>
</div>

<!-- Include jsTree CSS and JavaScript -->
<link rel="stylesheet" href="<?=url('module/disk_usage/get_jstree_file/jstree.min.css')?>" type="text/css">
<link rel="stylesheet" href="<?=url('module/disk_usage/get_jstree_file/jstree-theme.css')?>" type="text/css">
<script src="<?=url('module/disk_usage/get_jstree_file/jstree.min.js')?>" nonce="<?php echo htmlspecialchars(isset($_SESSION['g_nonce']) ? $_SESSION['g_nonce'] : ''); ?>"></script>

<style nonce="<?php echo htmlspecialchars(isset($_SESSION['g_nonce']) ? $_SESSION['g_nonce'] : ''); ?>">
    /* Override jsTree default icons with Font Awesome 6 */
    .jstree-default .jstree-themeicon-custom,
    .jstree-default .jstree-icon,
    .jstree-default-small .jstree-themeicon-custom,
    .jstree-default-small .jstree-icon,
    .jstree-default-large .jstree-themeicon-custom,
    .jstree-default-large .jstree-icon {
        background-image: none !important;
    }
    
    /* Fix text color issues with dark themes by disabling default colors */
    .jstree-default .jstree-anchor,
    .jstree-default .jstree-icon {
        color: inherit !important;
    }
    
    /* Add loading animation with Font Awesome 6 */
    .jstree-default .jstree-loading > .jstree-ocl,
    .jstree-default-small .jstree-loading > .jstree-ocl,
    .jstree-default-large .jstree-loading > .jstree-ocl {
        background-image: none !important;
    }
    
    .jstree-default .jstree-loading > .jstree-ocl:before,
    .jstree-default-small .jstree-loading > .jstree-ocl:before,
    .jstree-default-large .jstree-loading > .jstree-ocl:before {
        content: "\f110";
        font-family: "Font Awesome 6 Free";
        font-weight: 900;
        display: inline-block;
        animation: fa-spin 2s infinite linear;
    }
    
    /* Use Font Awesome icons for nodes */
    .jstree-default .jstree-node,
    .jstree-default-small .jstree-node,
    .jstree-default-large .jstree-node {
        background-image: none;
    }
    
    /* Open/closed state indicators */
    .jstree-default .jstree-closed > .jstree-ocl:before {
        content: "\f0da";
        font-family: "Font Awesome 6 Free";
        font-weight: 900;
        display: inline-block;
    }
    
    .jstree-default .jstree-open > .jstree-ocl:before {
        content: "\f0d7";
        font-family: "Font Awesome 6 Free";
        font-weight: 900;
        display: inline-block;
    }
    
    .jstree-default .jstree-leaf > .jstree-ocl:before {
        content: "";
        display: inline-block;
    }
    
    /* Folder icons */
    .jstree-default .jstree-themeicon:before {
        content: "\f07b";
        font-family: "Font Awesome 6 Free";
        font-weight: 900;
        display: inline-block;
    }
    
    .jstree-default .jstree-open > .jstree-anchor .jstree-themeicon:before {
        content: "\f07c";
    }
    
    /* Dark theme specific styling for timestamp */
    .Darkly #last-updated,
    .Solar #last-updated,
    .Slate #last-updated,
    .SlateMini #last-updated,
    .Cyborg #last-updated,
    .Superhero #last-updated {
        color: rgba(255, 255, 255, 0.85) !important;
    }
</style>

<script nonce="<?php echo htmlspecialchars(isset($_SESSION['g_nonce']) ? $_SESSION['g_nonce'] : ''); ?>">
    $(document).on('appReady', function() {
        // Format file size (stored in KB; fileSize expects bytes, 1000-based)
        // Match listing: blank for zero / invalid
        function formatSize(size) {
            var sizeInKB = parseInt(size, 10);
            if (isNaN(sizeInKB) || sizeInKB <= 0) {
                return '';
            }
            return fileSize(sizeInKB * 1000, 2);
        }

        function formatSizeLabel(name, size) {
            var formatted = formatSize(size);
            return formatted ? (name + ' (' + formatted + ')') : name;
        }

        // Hide folders below 100 MB (1000-based KB, matches formatSize())
        var MIN_SIZE_KB = 100000;

        function passesSizeFilter(node) {
            return parseInt(node.size, 10) >= MIN_SIZE_KB;
        }
        
        // Format Unix timestamp with proper timezone handling
        function formatTimestamp(timestamp) {
            if (!timestamp) return '-';
            
            if (typeof timestamp === 'string') {
                timestamp = parseInt(timestamp, 10);
            }
            
            if (typeof timestamp !== 'number' || isNaN(timestamp)) {
                return timestamp.toString();
            }

            var date = moment.unix(timestamp);
            return '<span title="' + date.format('llll') + '">' + date.fromNow() + '</span>';
        }

        // Map one directory level for jsTree; nested levels stay lazy (children: true)
        function mapLevel(nodes) {
            if (!nodes || !nodes.length) {
                return [];
            }
            var sorted = nodes.filter(passesSizeFilter).slice().sort(function(a, b) {
                return b.size - a.size;
            });
            return sorted.map(function(node) {
                var name = (node.path || '').split('/').pop() || node.path || '/';
                var visibleKids = (node.children || []).filter(passesSizeFilter);
                var hasKids = visibleKids.length > 0;
                return {
                    text: formatSizeLabel(name, node.size),
                    icon: 'fa fa-folder',
                    // true = lazy-load on open; [] = leaf
                    children: hasKids ? true : [],
                    data: { children: node.children || [] }
                };
            });
        }

        // Root opened with first-level children only; deeper folders load on click
        function buildRootNode(targetData) {
            return {
                text: formatSizeLabel(targetData.path, targetData.size),
                icon: 'fa fa-folder',
                state: { opened: true },
                children: mapLevel(targetData.directories || [])
            };
        }

        function setContainerMessage(selector, messageHtml) {
            $(selector).html(messageHtml);
        }

        function initTree(containerId, data, path, emptyKey) {
            var $container = $(containerId);
            var targetData = null;
            if (data && data.target_directories) {
                data.target_directories.forEach(function(dir) {
                    if (dir.path === path) {
                        targetData = dir;
                    }
                });
            }

            if (!targetData) {
                setContainerMessage(containerId, '<div class="alert alert-warning">' + i18n.t(emptyKey) + '</div>');
                return;
            }

            try {
                $container.jstree('destroy');
            } catch (e) {}

            $container.jstree({
                'core': {
                    // Blob Workers hang in some embedded browsers (e.g. Cursor IDE tab);
                    // keep model build on the main thread so trees always leave "Loading…".
                    'worker': false,
                    'data': function (node, callback) {
                        if (node.id === '#') {
                            callback([buildRootNode(targetData)]);
                            return;
                        }
                        var kids = (node.data && node.data.children) ? node.data.children : [];
                        callback(mapLevel(kids));
                    },
                    'themes': {
                        'name': 'default',
                        'responsive': true,
                        'variant': 'small'
                    }
                }
            });
        }
        
        // Load disk usage data
        function loadDiskUsageData() {
            var containers = [
                '#applications-container',
                '#library-container',
                '#users-container'
            ];
            var loadingHtml = '<div class="text-center"><i class="fa fa-spinner fa-spin fa-3x"></i><br>' + i18n.t('disk_usage.loading') + '</div>';
            containers.forEach(function(id) {
                setContainerMessage(id, loadingHtml);
            });
            
            $.getJSON(appUrl + '/module/disk_usage/get_data/' + serialNumber, function(data) {
                if (!data || $.isEmptyObject(data)) {
                    var noDataHtml = '<div class="alert alert-warning">' + i18n.t('disk_usage.no_data') + '</div>';
                    containers.forEach(function(id) {
                        setContainerMessage(id, noDataHtml);
                    });
                    $('#timestamp-value').text('-');
                    return;
                }
                
                if (data.timestamp) {
                    $('#timestamp-value').html(formatTimestamp(data.timestamp));
                } else {
                    $('#timestamp-value').text('-');
                }
                
                if (data.target_directories) {
                    initTree('#applications-container', data, '/Applications', 'disk_usage.no_applications_data');
                    initTree('#library-container', data, '/Library', 'disk_usage.no_library_data');
                    initTree('#users-container', data, '/Users', 'disk_usage.no_users_data');
                } else {
                    var noDataHtml = '<div class="alert alert-warning">' + i18n.t('disk_usage.no_data') + '</div>';
                    containers.forEach(function(id) {
                        setContainerMessage(id, noDataHtml);
                    });
                }
            }).fail(function() {
                var errorHtml = '<div class="alert alert-danger">' + i18n.t('disk_usage.data_load_error') + '</div>';
                containers.forEach(function(id) {
                    setContainerMessage(id, errorHtml);
                });
                $('#timestamp-value').text('-');
            });
        }
        
        loadDiskUsageData();
    });
</script>
