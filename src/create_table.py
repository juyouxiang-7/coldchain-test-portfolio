from tools import Tools

sql = """
CREATE TABLE IF NOT EXISTS failure_analysis (
    id                 INT AUTO_INCREMENT PRIMARY KEY,
    test_name          VARCHAR(255) NOT NULL,
    summary            VARCHAR(500),
    root_cause         TEXT,
    troubleshooting    TEXT,
    fix_suggestion     TEXT,
    confidence         VARCHAR(20),
    confidence_reason  VARCHAR(500),
    raw_log            TEXT,
    created_at         DATETIME DEFAULT CURRENT_TIMESTAMP,
    INDEX idx_test_name (test_name),
    INDEX idx_created_at (created_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
"""
Tools.execute(sql)
print("建表完成")

print(Tools.query_one("SELECT COUNT(*) FROM failure_analysis"))