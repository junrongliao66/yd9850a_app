#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
根据配置文件创建新表并插入测试数据
"""

import pymysql
from datetime import datetime
from pathlib import Path
from config_io import load_system_config

def create_new_table_and_insert():
    """创建新表并插入测试数据"""
    print("=" * 70)
    print("根据配置文件创建新表并插入数据")
    print("=" * 70)

    # 加载配置文件
    ini_path = Path("systemdata.ini")
    cfg = load_system_config(ini_path)

    print("\n[配置文件信息]")
    print(f"  数据库服务器: {cfg.server_ip}:{cfg.server_port}")
    print(f"  数据库名称: {cfg.server_database}")
    print(f"  用户名: {cfg.server_user}")
    print(f"  工位: {cfg.server_station}")
    print(f"  设备编号: {cfg.device_name}")
    print(f"  产品型号: 从配置文件中读取")

    # 数据库配置
    db_config = {
        'host': cfg.server_ip,
        'port': cfg.server_port,
        'user': cfg.server_user,
        'password': cfg.server_pass,
        'database': cfg.server_database,
        'charset': 'utf8mb4',
        'connect_timeout': 5
    }

    # 新表名（使用中文列名）
    new_table_name = "ny_test_records_2026"

    # 创建表的SQL（使用中文列名）
    create_table_sql = f"""
    CREATE TABLE IF NOT EXISTS {new_table_name} (
        编号           INT AUTO_INCREMENT PRIMARY KEY,
        测试时间       DATETIME     NOT NULL,
        工位           VARCHAR(128) DEFAULT '',
        条码           VARCHAR(256) DEFAULT '',
        电压           DOUBLE       DEFAULT 0 COMMENT '电压(V)',
        电流           DOUBLE       DEFAULT 0 COMMENT '电流(mA)',
        缓冲时间       DOUBLE       DEFAULT 0 COMMENT '测试时间(s)',
        分选结果       VARCHAR(64)  DEFAULT '',
        是否通过       TINYINT      DEFAULT 0 COMMENT '1=通过, 0=失败',
        设备编号       VARCHAR(64)  DEFAULT '',
        产品型号       VARCHAR(128) DEFAULT ''
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='耐压测试记录'
    """

    # 插入数据的SQL
    insert_sql = f"""
    INSERT INTO {new_table_name}
        (测试时间, 工位, 条码, 电压, 电流, 缓冲时间, 分选结果, 是否通过, 设备编号, 产品型号)
    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
    """

    # 模拟测试数据
    test_records = [
        {
            "barcode": "SZXNY001",
            "voltage": 4000.0,
            "current": 2.50,
            "buffer_time": 5.0,
            "sort_result": "测试通过",
            "is_pass": 1
        },
        {
            "barcode": "SZXNY002",
            "voltage": 4000.0,
            "current": 3.20,
            "buffer_time": 5.0,
            "sort_result": "测试通过",
            "is_pass": 1
        },
        {
            "barcode": "SZXNY003",
            "voltage": 4000.0,
            "current": 4.80,
            "buffer_time": 5.0,
            "sort_result": "测试通过",
            "is_pass": 1
        },
        {
            "barcode": "SZXNY004",
            "voltage": 4000.0,
            "current": 5.80,
            "buffer_time": 5.0,
            "sort_result": "电流上限报警",
            "is_pass": 0
        },
        {
            "barcode": "SZXNY005",
            "voltage": 4000.0,
            "current": 0.30,
            "buffer_time": 5.0,
            "sort_result": "电流下限报警",
            "is_pass": 0
        },
        {
            "barcode": "SZXNY006",
            "voltage": 2800.0,
            "current": 18.50,
            "buffer_time": 2.8,
            "sort_result": "耐压崩溃",
            "is_pass": 0
        },
        {
            "barcode": "SZXNY007",
            "voltage": 4000.0,
            "current": 4.90,
            "buffer_time": 4.5,
            "sort_result": "电弧测试报警",
            "is_pass": 0
        },
        {
            "barcode": "SZXNY008",
            "voltage": 4000.0,
            "current": 3.80,
            "buffer_time": 5.0,
            "sort_result": "测试通过",
            "is_pass": 1
        }
    ]

    print(f"\n[尝试连接数据库...]")
    try:
        conn = pymysql.connect(**db_config)
        print("[OK] 数据库连接成功！")

        # 检查现有表
        print(f"\n[检查现有表...]")
        with conn.cursor() as cur:
            cur.execute("SHOW TABLES")
            tables = [table[0] for table in cur.fetchall()]
            print(f"  现有表: {', '.join(tables)}")

        # 创建新表
        print(f"\n[创建新表: {new_table_name}]")
        with conn.cursor() as cur:
            cur.execute(create_table_sql)
            print("[OK] 新表创建成功！")

        # 查看新表结构
        print(f"\n[新表结构]")
        with conn.cursor() as cur:
            cur.execute(f"DESCRIBE {new_table_name}")
            columns = cur.fetchall()
            print(f"  {'列名':<15} {'数据类型':<20} {'允许空':<10} {'键':<10} {'默认值':<15} {'备注'}")
            print("  " + "-" * 80)
            for col in columns:
                print(f"  {col[0]:<15} {col[1]:<20} {col[2]:<10} {col[3]:<10} {str(col[4]):<15} {col[5] or ''}")

        # 插入数据
        print(f"\n[开始插入测试数据...]")
        for i, record in enumerate(test_records, 1):
            try:
                with conn.cursor() as cur:
                    cur.execute(insert_sql, (
                        datetime.now(),
                        cfg.server_station,
                        record['barcode'],
                        record['voltage'],
                        record['current'],
                        record['buffer_time'],
                        record['sort_result'],
                        record['is_pass'],
                        cfg.device_name,
                        "SZXNY115440-80A"  # 产品型号
                    ))
                conn.commit()

                status = "[OK] 通过" if record['is_pass'] else "[FAIL] 失败"
                print(f"  记录 {i}: {record['barcode']} - "
                      f"电压={record['voltage']:.1f}V, "
                      f"电流={record['current']:.2f}mA, "
                      f"时间={record['buffer_time']:.1f}s, "
                      f"结果={record['sort_result']} {status}")
            except Exception as e:
                print(f"  记录 {i}: 插入失败 - {e}")
                conn.rollback()

        # 查询统计
        print(f"\n[查询统计信息...]")
        with conn.cursor() as cur:
            cur.execute(f"SELECT COUNT(*) as total FROM {new_table_name}")
            total = cur.fetchone()[0]

            cur.execute(f"SELECT COUNT(*) as passed FROM {new_table_name} WHERE 是否通过 = 1")
            passed = cur.fetchone()[0]

            cur.execute(f"SELECT COUNT(*) as failed FROM {new_table_name} WHERE 是否通过 = 0")
            failed = cur.fetchone()[0]

            cur.execute(f"SELECT 分选结果, COUNT(*) as cnt FROM {new_table_name} GROUP BY 分选结果")
            result_stats = cur.fetchall()

        print(f"  总记录数: {total}")
        print(f"  通过: {passed}")
        print(f"  失败: {failed}")
        print(f"  通过率: {passed/total*100:.1f}%" if total > 0 else "  通过率: --")

        print("\n  结果分布:")
        for result, count in result_stats:
            print(f"    {result}: {count}")

        # 查询最新记录
        print(f"\n[最新5条记录]")
        with conn.cursor() as cur:
            cur.execute(f"""
                SELECT 编号, 测试时间, 工位, 条码, 电压, 电流, 缓冲时间, 分选结果, 是否通过, 设备编号, 产品型号
                FROM {new_table_name}
                ORDER BY 编号 DESC
                LIMIT 5
            """)
            records = cur.fetchall()

            print(f"  {'编号':<6} {'时间':<19} {'工位':<10} {'条码':<12} {'电压':<8} {'电流':<8} {'时间':<8} {'结果':<12} {'状态'}")
            print("  " + "-" * 100)
            for row in records:
                (id_val, test_time, station, barcode, voltage, current, buffer_time, sort_result, is_pass, device_name, product_model) = row
                time_str = test_time.strftime('%Y-%m-%d %H:%M:%S')
                status = "通过" if is_pass else "失败"
                print(f"  {id_val:<6} {time_str:<19} {station:<10} {barcode:<12} {voltage:<8.1f} {current:<8.2f} {buffer_time:<8.1f} {sort_result:<12} {status}")

        conn.close()
        print("\n" + "=" * 70)
        print("新表创建和数据插入完成！")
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
    create_new_table_and_insert()
