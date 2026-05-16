#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
模拟数据库插入测试
演示如何将测试数据插入MySQL数据库
"""

import pymysql
from datetime import datetime
from pathlib import Path

# 数据库建表SQL
_DB_CREATE_TABLE = """
CREATE TABLE IF NOT EXISTS yd9850_records (
    id           INT AUTO_INCREMENT PRIMARY KEY,
    test_time    DATETIME     NOT NULL,
    station      VARCHAR(128) DEFAULT '',
    barcode      VARCHAR(256) DEFAULT '',
    main1        DOUBLE       DEFAULT 0,
    main2        DOUBLE       DEFAULT 0,
    buffer_time  DOUBLE       DEFAULT 0,
    sort_result  VARCHAR(64)  DEFAULT '',
    is_pass      TINYINT      DEFAULT 0
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
"""

# 数据插入SQL
_DB_INSERT = """
INSERT INTO yd9850_records
    (test_time, station, barcode, main1, main2, buffer_time, sort_result, is_pass)
VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
"""

def simulate_database_insert():
    """模拟数据库插入操作"""
    print("=" * 70)
    print("模拟数据库插入测试")
    print("=" * 70)

    # 模拟测试数据
    test_records = [
        {
            "barcode": "TEST001",
            "main1": 4000.0,      # 电压
            "main2": 2.50,        # 电流
            "buffer_time": 5.0,   # 测试时间
            "sort_result": "测试通过",
            "is_pass": 1
        },
        {
            "barcode": "TEST002", 
            "main1": 4000.0,
            "main2": 3.20,
            "buffer_time": 5.0,
            "sort_result": "测试通过",
            "is_pass": 1
        },
        {
            "barcode": "TEST003",
            "main1": 4000.0,
            "main2": 5.80,
            "buffer_time": 5.0,
            "sort_result": "电流上限报警",
            "is_pass": 0
        },
        {
            "barcode": "TEST004",
            "main1": 2800.0,
            "main2": 18.50,
            "buffer_time": 2.8,
            "sort_result": "耐压崩溃",
            "is_pass": 0
        }
    ]

    # 数据库配置
    db_config = {
        'host': '10.168.3.99',
        'port': 3306,
        'user': 'dianzu',
        'password': 'dianzu',
        'database': 'dianzu',
        'charset': 'utf8mb4',
        'connect_timeout': 5
    }

    station = "测试机"

    print("\n[数据库配置]")
    print(f"  服务器: {db_config['host']}:{db_config['port']}")
    print(f"  数据库: {db_config['database']}")
    print(f"  工位: {station}")

    print("\n[尝试连接数据库...]")
    try:
        conn = pymysql.connect(**db_config)
        print("[OK] 数据库连接成功！\n")

        # 创建表
        print("[创建/检查表结构...]")
        with conn.cursor() as cur:
            cur.execute(_DB_CREATE_TABLE)
            print("[OK] 表结构检查完成\n")

        # 插入数据
        print("[开始插入测试数据...]")
        for i, record in enumerate(test_records, 1):
            try:
                with conn.cursor() as cur:
                    cur.execute(_DB_INSERT, (
                        datetime.now(),
                        station,
                        record['barcode'],
                        record['main1'],
                        record['main2'],
                        record['buffer_time'],
                        record['sort_result'],
                        record['is_pass']
                    ))
                conn.commit()
                
                status = "[OK] 通过" if record['is_pass'] else "[FAIL] 失败"
                print(f"  记录 {i}: {record['barcode']} - "
                      f"电压={record['main1']:.1f}V, "
                      f"电流={record['main2']:.2f}mA, "
                      f"时间={record['buffer_time']:.1f}s, "
                      f"结果={record['sort_result']} {status}")
            except Exception as e:
                print(f"  记录 {i}: 插入失败 - {e}")
                conn.rollback()

        # 查询统计
        print("\n[查询统计信息...]")
        with conn.cursor() as cur:
            cur.execute("SELECT COUNT(*) as total FROM yd9850_records")
            total = cur.fetchone()[0]
            
            cur.execute("SELECT COUNT(*) as passed FROM yd9850_records WHERE is_pass = 1")
            passed = cur.fetchone()[0]
            
            cur.execute("SELECT COUNT(*) as failed FROM yd9850_records WHERE is_pass = 0")
            failed = cur.fetchone()[0]
            
            cur.execute("SELECT sort_result, COUNT(*) as cnt FROM yd9850_records GROUP BY sort_result")
            result_stats = cur.fetchall()

        print(f"  总记录数: {total}")
        print(f"  通过: {passed}")
        print(f"  失败: {failed}")
        print(f"  通过率: {passed/total*100:.1f}%" if total > 0 else "  通过率: --")
        
        print("\n  结果分布:")
        for result, count in result_stats:
            print(f"    {result}: {count}")

        # 查询最新记录
        print("\n[最新5条记录]")
        with conn.cursor() as cur:
            cur.execute("""
                SELECT id, test_time, barcode, main1, main2, buffer_time, sort_result, is_pass 
                FROM yd9850_records 
                ORDER BY id DESC 
                LIMIT 5
            """)
            records = cur.fetchall()
            
            print(f"  {'ID':<5} {'时间':<19} {'条码':<12} {'电压':<8} {'电流':<8} {'时间':<8} {'结果':<12} {'状态'}")
            print("  " + "-" * 90)
            for row in records:
                (id_val, test_time, barcode, main1, main2, buffer_time, sort_result, is_pass) = row
                time_str = test_time.strftime('%Y-%m-%d %H:%M:%S')
                status = "通过" if is_pass else "失败"
                print(f"  {id_val:<5} {time_str:<19} {barcode:<12} {main1:<8.1f} {main2:<8.2f} {buffer_time:<8.1f} {sort_result:<12} {status}")

        conn.close()
        print("\n" + "=" * 70)
        print("模拟插入测试完成！")
        print("=" * 70)

    except pymysql.err.OperationalError as e:
        print(f"[ERROR] 数据库连接失败: {e}")
        print("请检查:")
        print("  1. 数据库服务器是否启动")
        print("  2. 网络连接是否正常")
        print("  3. 数据库配置是否正确")
    except Exception as e:
        print(f"[ERROR] 发生异常: {e}")

if __name__ == '__main__':
    simulate_database_insert()
