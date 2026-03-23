# -*- coding: utf-8 -*-
"""
库存数据自动化分析与预警系统
功能：
1. 读取商品库存数据表
2. 自动识别库存过低/积压商品
3. 统计周转率、缺货率
4. 生成可视化图表
5. 输出库存预警清单
"""

import pandas as pd
import numpy as np
import matplotlib
matplotlib.use('Agg')  # 使用非交互式后端
import matplotlib.pyplot as plt
from datetime import datetime, timedelta
import warnings
warnings.filterwarnings('ignore')

# 设置中文字体
plt.rcParams['font.sans-serif'] = ['SimHei', 'Microsoft YaHei', 'Arial Unicode MS']
plt.rcParams['axes.unicode_minus'] = False


class InventoryAnalyzer:
    """库存数据自动化分析器"""

    def __init__(self, data_path=None):
        """
        初始化分析器
        :param data_path: 库存数据文件路径，如果为None则生成示例数据
        """
        self.data_path = data_path
        self.df = None
        self.low_stock_items = None
        self.overstock_items = None
        self.analysis_results = {}

    def generate_sample_data(self, num_products=50):
        """
        生成示例库存数据
        字段说明：
        - product_id: 商品ID
        - product_name: 商品名称
        - category: 商品类别
        - current_stock: 当前库存
        - safety_stock: 安全库存
        - max_stock: 最大库存
        - unit_cost: 单位成本
        - sales_day_1~7: 近7天每日销量
        """
        np.random.seed(42)

        categories = ['电子产品', '服装', '食品', '家居', '图书', '运动器材', '美妆']

        data = {
            'product_id': [f'P{str(i).zfill(4)}' for i in range(1, num_products + 1)],
            'product_name': [f'商品{i}' for i in range(1, num_products + 1)],
            'category': np.random.choice(categories, num_products),
            'current_stock': np.random.randint(0, 500, num_products),
            'safety_stock': np.random.randint(20, 100, num_products),
            'max_stock': np.random.randint(200, 800, num_products),
            'unit_cost': np.random.uniform(10, 500, num_products).round(2),
        }

        # 生成近7天销量数据
        for day in range(1, 8):
            data[f'sales_day_{day}'] = np.random.randint(0, 50, num_products)

        self.df = pd.DataFrame(data)

        # 确保当前库存不超过最大库存
        self.df['current_stock'] = self.df.apply(
            lambda x: min(x['current_stock'], x['max_stock']), axis=1
        )

        # 人为制造一些低库存和积压库存的情况用于测试
        # 设置一些低库存商品
        low_stock_indices = np.random.choice(self.df.index, 5, replace=False)
        for idx in low_stock_indices:
            self.df.at[idx, 'current_stock'] = np.random.randint(0, self.df.at[idx, 'safety_stock'])

        # 设置一些积压库存商品
        overstock_indices = np.random.choice(
            [i for i in self.df.index if i not in low_stock_indices], 5, replace=False
        )
        for idx in overstock_indices:
            self.df.at[idx, 'current_stock'] = self.df.at[idx, 'max_stock']
            # 积压商品销量很低
            for day in range(1, 8):
                self.df.at[idx, f'sales_day_{day}'] = np.random.randint(0, 3)

        return self.df

    def load_data(self, file_path=None):
        """
        加载库存数据
        支持格式：CSV, Excel
        """
        if file_path:
            self.data_path = file_path

        if self.data_path is None:
            print("未提供数据文件路径，生成示例数据...")
            return self.generate_sample_data()

        try:
            if self.data_path.endswith('.csv'):
                self.df = pd.read_csv(self.data_path, encoding='utf-8')
            elif self.data_path.endswith(('.xlsx', '.xls')):
                self.df = pd.read_excel(self.data_path)
            else:
                raise ValueError("不支持的文件格式，请使用CSV或Excel文件")

            print(f"成功加载数据：{len(self.df)} 条记录")
            return self.df

        except Exception as e:
            print(f"加载数据失败：{e}")
            print("生成示例数据...")
            return self.generate_sample_data()

    def calculate_sales_metrics(self):
        """计算销量相关指标"""
        # 获取销量列
        sales_cols = [col for col in self.df.columns if col.startswith('sales_day_')]

        # 计算近7天总销量
        self.df['total_sales_7d'] = self.df[sales_cols].sum(axis=1)

        # 计算近7天日均销量
        self.df['avg_daily_sales'] = self.df['total_sales_7d'] / 7

        # 计算销量趋势（后3天 vs 前4天）
        self.df['sales_trend'] = (
            self.df[['sales_day_5', 'sales_day_6', 'sales_day_7']].sum(axis=1) -
            self.df[['sales_day_1', 'sales_day_2', 'sales_day_3', 'sales_day_4']].sum(axis=1)
        ) / 4

        # 计算库存可售天数
        self.df['days_of_supply'] = self.df.apply(
            lambda x: x['current_stock'] / x['avg_daily_sales'] if x['avg_daily_sales'] > 0 else 999,
            axis=1
        ).round(1)

        return self.df

    def identify_low_stock(self):
        """
        自动识别库存过低商品
        判断标准：
        1. 当前库存 <= 安全库存
        2. 可售天数 <= 7天且销量趋势上升
        """
        conditions = (
            (self.df['current_stock'] <= self.df['safety_stock']) |
            ((self.df['days_of_supply'] <= 7) & (self.df['sales_trend'] > 0))
        )

        self.low_stock_items = self.df[conditions].copy()
        self.low_stock_items['warning_type'] = '库存过低'
        self.low_stock_items['urgency_level'] = self.low_stock_items.apply(
            lambda x: '紧急' if x['current_stock'] == 0 else
                     '高' if x['current_stock'] <= x['safety_stock'] * 0.5 else '中',
            axis=1
        )

        return self.low_stock_items

    def identify_overstock(self):
        """
        自动识别库存积压商品
        判断标准：
        1. 当前库存 >= 最大库存 * 0.9
        2. 可售天数 >= 60天且近7天销量 < 10
        3. 库存周转率极低（低于平均值的一半）
        """
        # 计算库存周转率 = 销售成本 / 平均库存
        self.df['inventory_turnover'] = self.df.apply(
            lambda x: (x['total_sales_7d'] * x['unit_cost']) / (x['current_stock'] * x['unit_cost'])
            if x['current_stock'] > 0 else 0,
            axis=1
        ).round(2)

        avg_turnover = self.df['inventory_turnover'].mean()

        conditions = (
            (self.df['current_stock'] >= self.df['max_stock'] * 0.9) |
            ((self.df['days_of_supply'] >= 60) & (self.df['total_sales_7d'] < 10)) |
            (self.df['inventory_turnover'] < avg_turnover * 0.3)
        )

        self.overstock_items = self.df[conditions].copy()
        self.overstock_items['warning_type'] = '库存积压'
        self.overstock_items['urgency_level'] = self.overstock_items.apply(
            lambda x: '高' if x['days_of_supply'] >= 90 else '中',
            axis=1
        )

        return self.overstock_items

    def calculate_kpis(self):
        """计算关键绩效指标"""
        total_products = len(self.df)
        total_stock_value = (self.df['current_stock'] * self.df['unit_cost']).sum()

        # 库存周转率（年化）
        weekly_turnover = self.df['total_sales_7d'].sum() / self.df['current_stock'].sum()
        annual_turnover = weekly_turnover * 52

        # 缺货率
        out_of_stock = len(self.df[self.df['current_stock'] == 0])
        stockout_rate = (out_of_stock / total_products) * 100

        # 低库存率
        low_stock_count = len(self.low_stock_items) if self.low_stock_items is not None else 0
        low_stock_rate = (low_stock_count / total_products) * 100

        # 积压率
        overstock_count = len(self.overstock_items) if self.overstock_items is not None else 0
        overstock_rate = (overstock_count / total_products) * 100

        # 库存健康度评分（0-100）
        health_score = max(0, 100 - low_stock_rate * 2 - overstock_rate * 1.5)

        # 计算正常库存数量（确保不为负数）
        normal_stock_count = max(0, total_products - low_stock_count - overstock_count)

        self.analysis_results = {
            'total_products': total_products,
            'total_stock_value': round(total_stock_value, 2),
            'annual_turnover': round(annual_turnover, 2),
            'stockout_rate': round(stockout_rate, 2),
            'low_stock_rate': round(low_stock_rate, 2),
            'overstock_rate': round(overstock_rate, 2),
            'health_score': round(health_score, 1),
            'low_stock_count': low_stock_count,
            'overstock_count': overstock_count,
            'normal_stock_count': normal_stock_count
        }

        return self.analysis_results

    def create_visualizations(self, output_dir='./output'):
        """生成可视化图表"""
        import os
        os.makedirs(output_dir, exist_ok=True)

        # 设置图表样式
        try:
            plt.style.use('seaborn-v0_8-whitegrid')
        except:
            try:
                plt.style.use('seaborn-whitegrid')
            except:
                pass  # 使用默认样式
        fig = plt.figure(figsize=(20, 12))

        # 1. 库存水平分布柱状图
        ax1 = plt.subplot(2, 3, 1)
        stock_levels = pd.cut(
            self.df['current_stock'],
            bins=[0, 20, 50, 100, 200, 500, float('inf')],
            labels=['0-20', '21-50', '51-100', '101-200', '201-500', '500+']
        ).value_counts().sort_index()

        colors = ['#e74c3c', '#e67e22', '#f1c40f', '#2ecc71', '#3498db', '#9b59b6']
        bars = ax1.bar(stock_levels.index, stock_levels.values, color=colors, edgecolor='black', linewidth=1.2)
        ax1.set_xlabel('库存数量区间', fontsize=11, fontweight='bold')
        ax1.set_ylabel('商品数量', fontsize=11, fontweight='bold')
        ax1.set_title('库存水平分布', fontsize=13, fontweight='bold', pad=15)

        # 添加数值标签
        for bar in bars:
            height = bar.get_height()
            ax1.text(bar.get_x() + bar.get_width()/2., height,
                    f'{int(height)}',
                    ha='center', va='bottom', fontsize=10, fontweight='bold')

        # 2. 销量趋势折线图（按类别汇总）
        ax2 = plt.subplot(2, 3, 2)
        sales_cols = [col for col in self.df.columns if col.startswith('sales_day_')]
        days = [f'第{i}天' for i in range(1, 8)]

        category_sales = self.df.groupby('category')[sales_cols].sum()

        for idx, (category, row) in enumerate(category_sales.iterrows()):
            ax2.plot(days, row.values, marker='o', linewidth=2.5, markersize=6,
                    label=category, alpha=0.8)

        ax2.set_xlabel('时间', fontsize=11, fontweight='bold')
        ax2.set_ylabel('销量', fontsize=11, fontweight='bold')
        ax2.set_title('各类别近7天销量趋势', fontsize=13, fontweight='bold', pad=15)
        ax2.legend(loc='upper left', fontsize=9)
        ax2.grid(True, alpha=0.3)

        # 3. 缺货/积压商品占比饼图
        ax3 = plt.subplot(2, 3, 3)
        labels = ['正常库存', '库存过低', '库存积压']
        sizes = [
            self.analysis_results['normal_stock_count'],
            self.analysis_results['low_stock_count'],
            self.analysis_results['overstock_count']
        ]
        colors_pie = ['#2ecc71', '#e74c3c', '#f39c12']
        explode = (0, 0.05, 0.05)

        wedges, texts, autotexts = ax3.pie(
            sizes, explode=explode, labels=labels, colors=colors_pie,
            autopct='%1.1f%%', startangle=90, textprops={'fontsize': 11, 'fontweight': 'bold'}
        )
        ax3.set_title('库存状态分布', fontsize=13, fontweight='bold', pad=15)

        # 4. 各类别库存金额对比
        ax4 = plt.subplot(2, 3, 4)
        self.df['stock_value'] = self.df['current_stock'] * self.df['unit_cost']
        category_value = self.df.groupby('category')['stock_value'].sum().sort_values(ascending=True)

        bars = ax4.barh(category_value.index, category_value.values, color='#3498db', edgecolor='black')
        ax4.set_xlabel('库存金额（元）', fontsize=11, fontweight='bold')
        ax4.set_ylabel('商品类别', fontsize=11, fontweight='bold')
        ax4.set_title('各类别库存金额', fontsize=13, fontweight='bold', pad=15)

        for i, bar in enumerate(bars):
            width = bar.get_width()
            ax4.text(width, bar.get_y() + bar.get_height()/2.,
                    f'¥{width:,.0f}',
                    ha='left', va='center', fontsize=9, fontweight='bold')

        # 5. 库存周转率分布
        ax5 = plt.subplot(2, 3, 5)
        turnover_bins = pd.cut(
            self.df['inventory_turnover'],
            bins=[0, 0.5, 1, 2, 5, float('inf')],
            labels=['<0.5', '0.5-1', '1-2', '2-5', '5+']
        ).value_counts().sort_index()

        colors_turnover = ['#e74c3c', '#e67e22', '#f1c40f', '#2ecc71', '#1abc9c']
        bars = ax5.bar(turnover_bins.index, turnover_bins.values, color=colors_turnover, edgecolor='black')
        ax5.set_xlabel('周转率区间', fontsize=11, fontweight='bold')
        ax5.set_ylabel('商品数量', fontsize=11, fontweight='bold')
        ax5.set_title('库存周转率分布', fontsize=13, fontweight='bold', pad=15)

        for bar in bars:
            height = bar.get_height()
            ax5.text(bar.get_x() + bar.get_width()/2., height,
                    f'{int(height)}',
                    ha='center', va='bottom', fontsize=10, fontweight='bold')

        # 6. KPI指标仪表盘
        ax6 = plt.subplot(2, 3, 6)
        ax6.axis('off')

        kpis = [
            ('库存健康度评分', f"{self.analysis_results['health_score']}", '#2ecc71' if self.analysis_results['health_score'] >= 80 else '#f39c12' if self.analysis_results['health_score'] >= 60 else '#e74c3c'),
            ('总库存金额', f"¥{self.analysis_results['total_stock_value']:,.0f}", '#3498db'),
            ('年化周转率', f"{self.analysis_results['annual_turnover']:.2f}", '#9b59b6'),
            ('缺货率', f"{self.analysis_results['stockout_rate']:.1f}%", '#e74c3c'),
            ('低库存率', f"{self.analysis_results['low_stock_rate']:.1f}%", '#e67e22'),
            ('积压率', f"{self.analysis_results['overstock_rate']:.1f}%", '#f39c12'),
        ]

        for i, (label, value, color) in enumerate(kpis):
            y_pos = 0.85 - i * 0.15
            ax6.text(0.1, y_pos, label, fontsize=12, fontweight='bold', va='center')
            ax6.text(0.6, y_pos, value, fontsize=14, fontweight='bold', color=color, va='center')

        ax6.set_title('关键指标概览', fontsize=13, fontweight='bold', pad=15)

        plt.tight_layout(pad=3.0)
        plt.savefig(f'{output_dir}/inventory_analysis.png', dpi=150, bbox_inches='tight',
                   facecolor='white', edgecolor='none')
        plt.close()

        print(f"图表已保存至：{output_dir}/inventory_analysis.png")

    def export_warning_list(self, output_dir='./output'):
        """导出库存预警清单"""
        import os
        os.makedirs(output_dir, exist_ok=True)

        # 合并预警数据
        warning_list = []

        if self.low_stock_items is not None and len(self.low_stock_items) > 0:
            warning_list.append(self.low_stock_items[[
                'product_id', 'product_name', 'category', 'current_stock',
                'safety_stock', 'avg_daily_sales', 'days_of_supply',
                'warning_type', 'urgency_level'
            ]])

        if self.overstock_items is not None and len(self.overstock_items) > 0:
            warning_list.append(self.overstock_items[[
                'product_id', 'product_name', 'category', 'current_stock',
                'max_stock', 'avg_daily_sales', 'days_of_supply',
                'inventory_turnover', 'warning_type', 'urgency_level'
            ]])

        if warning_list:
            all_warnings = pd.concat(warning_list, ignore_index=True)
            all_warnings['report_date'] = datetime.now().strftime('%Y-%m-%d')

            # 导出Excel
            output_file = f'{output_dir}/inventory_warning_list.xlsx'
            all_warnings.to_excel(output_file, index=False, sheet_name='预警清单')

            # 同时导出CSV
            csv_file = f'{output_dir}/inventory_warning_list.csv'
            all_warnings.to_csv(csv_file, index=False, encoding='utf-8-sig')

            print(f"预警清单已导出：")
            print(f"  - Excel: {output_file}")
            print(f"  - CSV: {csv_file}")

            return all_warnings
        else:
            print("暂无预警商品")
            return None

    def print_summary(self):
        """打印分析摘要"""
        print("\n" + "="*60)
        print("           库存数据分析报告")
        print("="*60)
        print(f"报告生成时间：{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
        print("-"*60)

        print("\n【关键指标】")
        print(f"  商品总数：{self.analysis_results['total_products']} 个")
        print(f"  库存总金额：¥{self.analysis_results['total_stock_value']:,.2f}")
        print(f"  年化周转率：{self.analysis_results['annual_turnover']:.2f}")
        print(f"  库存健康度评分：{self.analysis_results['health_score']}/100")

        print("\n【库存状态分布】")
        print(f"  ✓ 正常库存：{self.analysis_results['normal_stock_count']} 个 ({self.analysis_results['normal_stock_count']/self.analysis_results['total_products']*100:.1f}%)")
        print(f"  ⚠ 库存过低：{self.analysis_results['low_stock_count']} 个 ({self.analysis_results['low_stock_rate']:.1f}%)")
        print(f"  ⚠ 库存积压：{self.analysis_results['overstock_count']} 个 ({self.analysis_results['overstock_rate']:.1f}%)")

        print("\n【库存过低商品】")
        if self.low_stock_items is not None and len(self.low_stock_items) > 0:
            for _, row in self.low_stock_items.head(5).iterrows():
                print(f"  - {row['product_id']} {row['product_name']} | "
                      f"当前库存: {row['current_stock']} | "
                      f"安全库存: {row['safety_stock']} | "
                      f"紧急程度: {row['urgency_level']}")
            if len(self.low_stock_items) > 5:
                print(f"  ... 还有 {len(self.low_stock_items) - 5} 个商品")
        else:
            print("  无")

        print("\n【库存积压商品】")
        if self.overstock_items is not None and len(self.overstock_items) > 0:
            for _, row in self.overstock_items.head(5).iterrows():
                print(f"  - {row['product_id']} {row['product_name']} | "
                      f"当前库存: {row['current_stock']} | "
                      f"可售天数: {row['days_of_supply']:.1f}天 | "
                      f"周转率: {row['inventory_turnover']:.2f}")
            if len(self.overstock_items) > 5:
                print(f"  ... 还有 {len(self.overstock_items) - 5} 个商品")
        else:
            print("  无")

        print("\n" + "="*60)

    def run_analysis(self, data_path=None, output_dir=None):
        """
        运行完整的库存分析流程

        :param data_path: 数据文件路径
        :param output_dir: 输出目录，默认为当前目录下的output文件夹
        """
        import os
        if output_dir is None:
            output_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'output')

        print("开始库存数据分析...")
        print(f"输出目录: {output_dir}\n")

        # 1. 加载数据
        self.load_data(data_path)

        # 2. 计算销量指标
        print("计算销量指标...")
        self.calculate_sales_metrics()

        # 3. 识别问题库存
        print("识别库存过低商品...")
        self.identify_low_stock()

        print("识别库存积压商品...")
        self.identify_overstock()

        # 4. 计算KPI
        print("计算关键指标...")
        self.calculate_kpis()

        # 5. 生成可视化
        print("生成可视化图表...")
        self.create_visualizations(output_dir)

        # 6. 导出预警清单
        print("导出预警清单...")
        self.export_warning_list(output_dir)

        # 7. 打印摘要
        self.print_summary()

        print(f"\n分析完成！所有结果已保存至：{output_dir}/")

        return self.analysis_results


def main():
    """主函数"""
    import sys

    # 创建分析器实例
    analyzer = InventoryAnalyzer()

    # 运行分析（使用示例数据）
    # 如果要使用自己的数据，请修改以下路径：
    # analyzer.run_analysis(data_path='your_inventory_data.csv')

    analyzer.run_analysis()

    print("\n提示：要使用自己的数据，请调用：", flush=True)
    print("  analyzer.run_analysis(data_path='数据文件路径.csv')", flush=True)
    print("\n数据文件应包含以下列：", flush=True)
    print("  - product_id: 商品ID", flush=True)
    print("  - product_name: 商品名称", flush=True)
    print("  - category: 商品类别", flush=True)
    print("  - current_stock: 当前库存", flush=True)
    print("  - safety_stock: 安全库存", flush=True)
    print("  - max_stock: 最大库存", flush=True)
    print("  - unit_cost: 单位成本", flush=True)
    print("  - sales_day_1~7: 近7天每日销量", flush=True)

    sys.stdout.flush()


if __name__ == '__main__':
    main()
