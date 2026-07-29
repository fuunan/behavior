# -*- coding: utf-8 -*-

################################################################################
## Form generated from reading UI file 'OFOhLwNM.ui'
##
## Created by: Qt User Interface Compiler version 6.8.0
##
## WARNING! All closes made in this file will be lost when recompiling UI file!
################################################################################

from PySide6.QtCore import (QCoreApplication, QDate, QDateTime, QLocale,
    QMetaObject, QObject, QPoint, QRect,QRectF,
    QSize, QTime, QUrl, Qt,QPointF)
from PySide6.QtGui import (QBrush, QColor, QConicalGradient, QCursor,
    QFont, QFontDatabase, QGradient, QIcon,QPen,
    QImage, QKeySequence, QLinearGradient, QPainter,
    QPainterPath,
    QPalette, QPixmap, QRadialGradient, QTransform,QPolygonF)
from PySide6.QtWidgets import (QApplication, QGraphicsView,QGraphicsScene, QLabel, QMainWindow,
    QMenuBar, QPushButton, QSizePolicy, QStatusBar,QGraphicsEllipseItem,
    QTextEdit, QWidget, QFileDialog,QMessageBox, QGraphicsLineItem,QGraphicsRectItem,QGraphicsPolygonItem,QGraphicsPixmapItem,
    QGraphicsPathItem)
import sys,os
import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
from scipy.ndimage import gaussian_filter
from io import BytesIO


class Ui_MainWindow(object):
    def setupUi(self, MainWindow):
        if not MainWindow.objectName():
            MainWindow.setObjectName(u"Open Filed")
        MainWindow.setEnabled(True)
        MainWindow.resize(1106, 613)
        self.centralwidget = QWidget(MainWindow)
        self.centralwidget.setObjectName(u"centralwidget")
        self.Chose_pic = QPushButton(self.centralwidget)
        self.Chose_pic.setObjectName(u"Chose_pic")
        self.Chose_pic.setGeometry(QRect(970, 40, 120, 31))
        font = QFont()
        font.setFamilies([u"Arial"])
        font.setPointSize(12)
        self.Chose_pic.setFont(font)
        self.load_pic = QPushButton(self.centralwidget)
        self.load_pic.setObjectName(u"load_pic")
        self.load_pic.setGeometry(QRect(970, 80, 120, 31))
        self.load_pic.setFont(font)
        self.pic_path = QTextEdit(self.centralwidget)
        self.pic_path.setObjectName(u"pic_path")
        self.pic_path.setGeometry(QRect(703, 40, 261, 31))
        self.pic_name = QTextEdit(self.centralwidget)
        self.pic_name.setObjectName(u"pic_name")
        self.pic_name.setGeometry(QRect(700, 80, 261, 31))
        self.draw_line = QPushButton(self.centralwidget)
        self.draw_line.setObjectName(u"draw_line")
        self.draw_line.setGeometry(QRect(700, 160, 120, 40))
        self.draw_line.setFont(font)
        self.scale = QTextEdit(self.centralwidget)
        self.scale.setObjectName(u"scale")
        self.scale.setGeometry(QRect(830, 160, 51, 41))
        self.comfirm_scale = QPushButton(self.centralwidget)
        self.comfirm_scale.setObjectName(u"comfirm_scale")
        self.comfirm_scale.setGeometry(QRect(900, 160, 120, 40))
        self.comfirm_scale.setFont(font)
        self.comfirm_scale.setIconSize(QSize(40, 16))
        self.Export_csv = QPushButton(self.centralwidget)
        self.Export_csv.setObjectName(u"Export_csv")
        self.Export_csv.setGeometry(QRect(969, 430, 121, 71))
        self.Export_csv.setFont(font)
        self.Export_csv.setIconSize(QSize(40, 16))
        self.draw_route = QPushButton(self.centralwidget)
        self.draw_route.setObjectName(u"draw_route")
        self.draw_route.setGeometry(QRect(700, 430, 120, 40))
        self.draw_route.setFont(font)
        self.heatmap = QPushButton(self.centralwidget)
        self.heatmap.setObjectName(u"heatmap")
        self.heatmap.setGeometry(QRect(839, 430, 121, 40))
        self.heatmap.setFont(font)
        self.heatmap.setIconSize(QSize(40, 16))
        self.csv_path = QTextEdit(self.centralwidget)
        self.csv_path.setObjectName(u"csv_path")
        self.csv_path.setGeometry(QRect(700, 310, 261, 31))
        self.load_csv = QPushButton(self.centralwidget)
        self.load_csv.setObjectName(u"load_csv")
        self.load_csv.setGeometry(QRect(970, 310, 120, 31))
        self.load_csv.setFont(font)
        self.close_area = QPushButton(self.centralwidget)
        self.close_area.setObjectName(u"close_area")
        self.close_area.setGeometry(QRect(830, 240, 120, 40))
        self.close_area.setFont(font)
        self.close_area.setIconSize(QSize(40, 16))
        self.open_area = QPushButton(self.centralwidget)
        self.open_area.setObjectName(u"open_area")
        self.open_area.setGeometry(QRect(700, 240, 120, 40))
        self.open_area.setFont(font)
        self.ratio = QTextEdit(self.centralwidget)
        self.ratio.setObjectName(u"ratio")
        self.ratio.setGeometry(QRect(1030, 160, 61, 41))
        self.label = QLabel(self.centralwidget)
        self.label.setObjectName(u"label")
        self.label.setGeometry(QRect(710, 10, 201, 31))
        font1 = QFont()
        font1.setFamilies([u"\u6977\u4f53"])
        font1.setPointSize(18)
        self.label.setFont(font1)
        self.label_2 = QLabel(self.centralwidget)
        self.label_2.setObjectName(u"label_2")
        self.label_2.setGeometry(QRect(700, 120, 201, 31))
        self.label_2.setFont(font1)
        self.label_3 = QLabel(self.centralwidget)
        self.label_3.setObjectName(u"label_3")
        self.label_3.setGeometry(QRect(700, 280, 201, 31))
        self.label_3.setFont(font1)
        self.graphicsView = QGraphicsView(self.centralwidget)
        self.graphicsView.setObjectName(u"graphicsView")
        self.graphicsView.setGeometry(QRect(20, 20, 640, 480))
        self.label_4 = QLabel(self.centralwidget)
        self.label_4.setObjectName(u"label_4")
        self.label_4.setGeometry(QRect(700, 210, 201, 31))
        self.label_4.setFont(font1)
        self.total_time = QTextEdit(self.centralwidget)
        self.total_time.setObjectName(u"total_time")
        self.total_time.setGeometry(QRect(900, 120, 51, 31))
        self.label_5 = QLabel(self.centralwidget)
        self.label_5.setObjectName(u"label_5")
        self.label_5.setGeometry(QRect(800, 120, 91, 31))
        font2 = QFont()
        font2.setFamilies([u"\u5b8b\u4f53"])
        font2.setPointSize(12)
        self.label_5.setFont(font2)
        self.pic_save_path = QTextEdit(self.centralwidget)
        self.pic_save_path.setObjectName(u"pic_save_path")
        self.pic_save_path.setGeometry(QRect(700, 350, 261, 31))
        self.pic_save_but = QPushButton(self.centralwidget)
        self.pic_save_but.setObjectName(u"pic_save_but")
        self.pic_save_but.setGeometry(QRect(970, 350, 120, 31))
        self.pic_save_but.setFont(font)
        self.csv_save_path = QTextEdit(self.centralwidget)
        self.csv_save_path.setObjectName(u"csv_save_path")
        self.csv_save_path.setGeometry(QRect(700, 390, 261, 31))
        self.csv_save_but = QPushButton(self.centralwidget)
        self.csv_save_but.setObjectName(u"csv_save_but")
        self.csv_save_but.setGeometry(QRect(970, 390, 120, 31))
        self.csv_save_but.setFont(font)
        self.draw_route_save = QPushButton(self.centralwidget)
        self.draw_route_save.setObjectName(u"draw_route_save")
        self.draw_route_save.setGeometry(QRect(700, 470, 120, 40))
        self.draw_route_save.setFont(font)
        self.heatmap_save = QPushButton(self.centralwidget)
        self.heatmap_save.setObjectName(u"heatmap_save")
        self.heatmap_save.setGeometry(QRect(839, 470, 121, 40))
        self.heatmap_save.setFont(font)
        self.heatmap_save.setIconSize(QSize(40, 16))
        self.state = QLabel(self.centralwidget)
        self.state.setObjectName(u"state")
        self.state.setGeometry(QRect(870, 520, 201, 31))
        self.state.setFont(font)
        self.old_area = QPushButton(self.centralwidget)
        self.old_area.setObjectName(u"old_area")
        self.old_area.setGeometry(QRect(960, 240, 121, 41))
        self.old_area.setFont(font)
        self.old_area.setIconSize(QSize(40, 16))
        MainWindow.setCentralWidget(self.centralwidget)
        self.menubar = QMenuBar(MainWindow)
        self.menubar.setObjectName(u"menubar")
        self.menubar.setGeometry(QRect(0, 0, 1106, 33))
        MainWindow.setMenuBar(self.menubar)
        self.statusbar = QStatusBar(MainWindow)
        self.statusbar.setObjectName(u"statusbar")
        MainWindow.setStatusBar(self.statusbar)

        self.retranslateUi(MainWindow)

        QMetaObject.connectSlotsByName(MainWindow)
    # setupUi

    def retranslateUi(self, MainWindow):
        MainWindow.setWindowTitle(QCoreApplication.translate("MainWindow", u"Open filed", None))
        self.Chose_pic.setText(QCoreApplication.translate("MainWindow", u"Chose pic", None))
        self.load_pic.setText(QCoreApplication.translate("MainWindow", u"load pic", None))
        self.draw_line.setText(QCoreApplication.translate("MainWindow", u"draw_bar", None))
        self.comfirm_scale.setText(QCoreApplication.translate("MainWindow", u"comfirm bar", None))
        self.Export_csv.setText(QCoreApplication.translate("MainWindow", u"export csv", None))
        self.draw_route.setText(QCoreApplication.translate("MainWindow", u"draw route", None))
        self.heatmap.setText(QCoreApplication.translate("MainWindow", u"heatmap", None))
        self.load_csv.setText(QCoreApplication.translate("MainWindow", u"Raw csv path", None))
        self.close_area.setText(QCoreApplication.translate("MainWindow", u"close area", None))
        self.open_area.setText(QCoreApplication.translate("MainWindow", u"open area", None))
        self.label.setText(QCoreApplication.translate("MainWindow", u"\u80cc\u666f", None))
        self.label_2.setText(QCoreApplication.translate("MainWindow", u"\u77eb\u6b63", None))
        self.label_3.setText(QCoreApplication.translate("MainWindow", u"\u6570\u636e\u5206\u6790", None))
        self.label_4.setText(QCoreApplication.translate("MainWindow", u"\u753b\u533a\u57df", None))
        self.label_5.setText(QCoreApplication.translate("MainWindow", u"\u5b9e\u9a8c\u603b\u65f6\u95f4", None))
        self.pic_save_but.setText(QCoreApplication.translate("MainWindow", u"Pic save path", None))
        self.csv_save_but.setText(QCoreApplication.translate("MainWindow", u"Csv save path", None))
        self.draw_route_save.setText(QCoreApplication.translate("MainWindow", u"export route", None))
        self.heatmap_save.setText(QCoreApplication.translate("MainWindow", u"export map", None))
        self.state.setText(QCoreApplication.translate("MainWindow", u"states", None))
        self.old_area.setText(QCoreApplication.translate("MainWindow", u"Old area", None))
    # retranslateUi





class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()

        # 创建Ui_MainWindow的实例
        self.ui = Ui_MainWindow()
        # 设置UI
        self.ui.setupUi(self)

        # 初始化图形场景
        self.scene = QGraphicsScene(self)
        self.scene_heatmap = QGraphicsScene(self)
        self.ui.graphicsView.setScene(self.scene)

        # 初始化图片文件路径
        self.imgfile = None

        self.start_point = None
        self.line_item = None
        self.drawing = False  # 标记当前是否处于绘制状态

        self.open_points = []  # 存储四个点
        self.close_points = []  # 存储四个点
        self.polygon_open_item = None
        self.polygon_close_item = None
        self.drawing_open_rectangle = False
        self.drawing_close_rectangle = False
        # 假设 self.ui.graphicsView 和 scene 已经初始化
        # self.ui.graphicsView.setScene(self.scene)
        
        # 连接按钮，用于开始绘制矩形
        self.ui.open_area.clicked.connect(self.start_drawing_open_rectangle) 
        self.ui.Chose_pic.clicked.connect(self.browse_image)
        self.ui.load_pic.clicked.connect(self.load_image)
        self.ui.draw_line.clicked.connect(self.start_drawing)
        self.ui.comfirm_scale.clicked.connect(self.calculate_line_length)
        self.ui.close_area.clicked.connect(self.start_drawing_close_rectangle)
        self.ui.load_csv.clicked.connect(self.open_csv_path)
        self.ui.draw_route.clicked.connect(self.load_draw_csv)
        self.ui.heatmap.clicked.connect(self.draw_heatmap)
        self.ui.Export_csv.clicked.connect(self.export_data)
        self.ui.heatmap_save.clicked.connect(self.save_heatmap)
        self.ui.draw_route_save.clicked.connect(self.save_route)
        self.ui.pic_save_but.clicked.connect(self.open_pic_save_path)
        self.ui.csv_save_but.clicked.connect(self.open_csv_save_path)
        self.ui.state.setStyleSheet("color: red;")
        self.ui.old_area.clicked.connect(self.load_old_area)
        self.ui.total_time.setPlainText("10")
        self.ui.scale.setPlainText("7")
    
        # 将自定义的鼠标点击事件处理器绑定到 graphicsView
        

    def browse_image(self):
        # Open file dialog to select an image
        if not self.ui.pic_path.toPlainText().strip():
            default_path = "E:"
        else:
            default_path = self.ui.pic_path.toPlainText().strip()
        imgfiles, _ = QFileDialog.getOpenFileName(self, "Open Image File",default_path, "Images (*.png *.jpg *.jpeg *.bmp *.gif)")
        if imgfiles:
            # 分离路径和文件名
            directory, filename = os.path.split(imgfiles)
            self.ui.pic_path.setText(directory)
            self.ui.pic_name.setText(filename)
            self.ID = filename.split(".")[0]
            self.imgfile = os.path.join(directory,filename)

    def load_image(self):
        # Load the image from the provided path
        if self.imgfile:
            self.pixmap = QPixmap(self.imgfile)
            # print(f"Loading image: {self.imgfile}, Is Null: {self.pixmap.isNull()}")
            if not self.pixmap.isNull():  # Check if the pixmap is valid
                if self.polygon_open_item is not None:
                    self.scene.removeItem(self.polygon_open_item)
                if self.polygon_close_item is not None:   
                    self.scene.removeItem(self.polygon_close_item)

                self.scene.clear()  # Clear the previous items in the scene
                self.scene.addPixmap(self.pixmap)  # Add the new pixmap to the scene
                self.ui.graphicsView.setScene(self.scene)
                self.ui.graphicsView.setSceneRect(self.pixmap.rect())  # Adjust the scene rectangle to the pixmap size
            else:
                QMessageBox.warning(self, "Error", "无法加载图像，请检查文件格式。")
        else:
            QMessageBox.warning(self, "Error", "没有选择任何图像文件。")

    def start_drawing(self):
        self.ui.draw_line.setStyleSheet("color: red;")
        self.ui.graphicsView.setCursor(Qt.CrossCursor)
        # 切换绘制状态
        self.drawing = not self.drawing
        if self.drawing:
            self.start_point = None  # 重置起点
            self.line_item = None  # 清空当前线段
            self.ui.graphicsView.setMouseTracking(True)  # 开启鼠标追踪
            self.ui.graphicsView.mousePressEvent = self.mouse_press_event  # 绑定鼠标按下事件
        else:
            self.ui.graphicsView.setMouseTracking(False)  # 关闭鼠标追踪
            self.ui.graphicsView.mousePressEvent = None  # 清除事件绑定

    def mouse_press_event(self, event):
        # 处理鼠标点击事件
        if event.button() == Qt.LeftButton and self.drawing:
            global_pos = event.globalPosition().toPoint()  # 获取全局坐标
            view_pos = self.ui.graphicsView.mapFromGlobal(global_pos)  # 转换为视图坐标
            pos = self.ui.graphicsView.mapToScene(view_pos)  # 转换为场景坐标

            if self.start_point is None:
                
                # 设置起点
                self.start_point = pos
                self.line_item = QGraphicsLineItem()  # 初始化线段
                self.line_item.setPen(QPen(Qt.red, 2))  # 设置线段颜色和宽度
                self.scene.addItem(self.line_item)  # 将线段添加到场景
            else:
                # 设置终点并更新线段
        
                self.line_item.setLine(self.start_point.x(), self.start_point.y(), pos.x(), pos.y())
                self.ui.draw_line.setStyleSheet("color: gray;")
                self.start = self.start_point
                self.end = pos
                self.start_point = None
                self.drawing = False
                self.ui.graphicsView.setCursor(Qt.ArrowCursor)

    def calculate_line_length(self):
        try:
            length = int(self.ui.scale.toPlainText().strip())
        except:
            QMessageBox.information("please enter the line length")

        if self.start and self.end and length:
            line_pixel = ((self.start.x() - self.end.x()) ** 2 +
                                (self.start.y() - self.end.y()) ** 2) ** 0.5
            self.pixel2lenth = length/line_pixel
            formatted_pixel2lenth = f"{self.pixel2lenth:.2f}"
            self.ui.ratio.setText(formatted_pixel2lenth)
        
        if self.line_item in self.ui.graphicsView.scene().items():  # 检查线段是否存在
            self.ui.graphicsView.scene().removeItem(self.line_item)  # 从场景中移除线段

            self.line_item = None 

    def start_drawing_open_rectangle(self):
        if self.polygon_open_item in self.ui.graphicsView.scene().items():
            self.ui.graphicsView.scene().removeItem(self.polygon_open_item)  # 从场景中移除线段
            self.polygon_open_item = None
 
        # 启用绘制模式
        self.ui.open_area.setStyleSheet("color: red;")
        self.drawing_open_rectangle = True
        self.open_points.clear()  # 清空之前的点
        self.ui.graphicsView.setCursor(Qt.CrossCursor)

        # 绑定鼠标点击事件
        self.ui.graphicsView.mousePressEvent = self.handle_mouse_click_open

    def handle_mouse_click_open(self, event):
        # 检查是否启用绘制模式
        if self.drawing_open_rectangle:
            # 将点击位置转换为场景坐标
            scene_pos = self.ui.graphicsView.mapToScene(event.position().toPoint())
            self.open_points.append(scene_pos)  # 添加当前点击的位置到点列表

            # 如果已经点击了四次，则绘制矩形
            if len(self.open_points) == 4:
                self.draw_open_rectangle()
                self.drawing_open_rectangle = False  # 结束绘制模式
                self.ui.graphicsView.setCursor(Qt.ArrowCursor)  # 恢复光标
                # 解除鼠标事件绑定
                self.ui.graphicsView.mousePressEvent = None

    def draw_open_rectangle(self):
        # 创建多边形以表示矩形
        polygon = QPolygonF(self.open_points)

        # 创建多边形项并设置颜色
        self.polygon_open_item = QGraphicsPolygonItem(polygon)
        pen = QPen(QColor(255, 0, 0))  # 创建 QPen 对象
        # pen.setStyle(Qt.DashLine)
        pen.setWidth(2)  # 设置边框宽度
        
        self.polygon_open_item.setPen(pen)  # 设置边框颜色
        # self.polygon_open_item.setBrush(QColor(200, 200, 255, 150))  # 设置填充颜色

        # 将多边形添加到场景中
        self.scene.addItem(self.polygon_open_item)
        self.ui.open_area.setStyleSheet("color: black;")

    def start_drawing_close_rectangle(self):
   
        if self.polygon_close_item in self.ui.graphicsView.scene().items():
            self.ui.graphicsView.scene().removeItem(self.polygon_close_item)  # 从场景中移除线段
            self.polygon_close_item = None
 
        # 启用绘制模式
        self.ui.close_area.setStyleSheet("color: red;")
        self.drawing_close_rectangle = True
        self.close_points.clear()  # 清空之前的点
        self.ui.graphicsView.setCursor(Qt.CrossCursor)

        # 绑定鼠标点击事件
        self.ui.graphicsView.mousePressEvent = self.handle_mouse_click_close

    def handle_mouse_click_close(self, event):
        # 检查是否启用绘制模式
        if self.drawing_close_rectangle:
            # 将点击位置转换为场景坐标
            scene_pos = self.ui.graphicsView.mapToScene(event.position().toPoint())
            self.close_points.append(scene_pos)  # 添加当前点击的位置到点列表

            # 如果已经点击了四次，则绘制矩形
            if len(self.close_points) == 4:
                self.draw_close_rectangle()
                self.drawing_close_rectangle = False  # 结束绘制模式
                self.ui.graphicsView.setCursor(Qt.ArrowCursor)  # 恢复光标
                # 解除鼠标事件绑定
                self.ui.graphicsView.mousePressEvent = None

    def draw_close_rectangle(self):
        # 创建多边形以表示矩形
        polygon = QPolygonF(self.close_points)

        # 创建多边形项并设置颜色
        self.polygon_close_item = QGraphicsPolygonItem(polygon)
        pen = QPen(QColor(0, 0, 255))  # 创建 QPen 对象
        pen.setWidth(2)  # 设置边框宽度
        # pen.setStyle(Qt.SolidLine)
        self.polygon_close_item.setPen(pen)  # 设置边框颜色
        # self.polygon_close_item.setBrush(QColor(200, 200, 255, 150))  # 设置填充颜色

        # 将多边形添加到场景中
        self.scene.addItem(self.polygon_close_item)
        self.ui.close_area.setStyleSheet("color: black;")



    
    def load_old_area(self):
        self.scene.addItem(self.polygon_open_item)
        self.scene.addItem(self.polygon_close_item)

    
    def open_csv_path(self):

        if not self.ui.csv_path.toPlainText().strip():
            default_csv_path2 = "E:"
            csv_path = QFileDialog.getExistingDirectory(self, "Open Directory", default_csv_path2)
            self.ui.csv_path.setText(csv_path)
    
    def load_draw_csv(self):

        if not self.ui.csv_path.toPlainText().strip():
            QMessageBox.information("please enter the line length")
        else:

            self.csv_path = self.ui.csv_path.toPlainText().strip()
        
        self.ui.state.setText("Drawing routes……")
        QApplication.processEvents()  # 立即更新界面
        csv_name = os.path.join(self.csv_path,self.ID+".csv")
        df = pd.read_csv(csv_name,index_col=0)
        in_or_out = []

        path_open = QPainterPath()
        path_close = QPainterPath()
        path_center = QPainterPath()
        open_started = False
        close_started = False
        center_started = False

        for index, row in df.iterrows():
            point = QPointF(row['X'], row['Y'])
            x = row['X']
            y = row['Y']

            if self.polygon_open_item.contains(point) and not self.polygon_close_item.contains(point):
                in_or_out.append("open")
                if not open_started: path_open.moveTo(x, y); open_started = True
                else: path_open.lineTo(x, y)
            elif self.polygon_close_item.contains(point) and not self.polygon_open_item.contains(point):
                in_or_out.append("close")
                if not close_started: path_close.moveTo(x, y); close_started = True
                else: path_close.lineTo(x, y)
            else:
                in_or_out.append("center")
                if not center_started: path_center.moveTo(x, y); center_started = True
                else: path_center.lineTo(x, y)

        open_item = QGraphicsPathItem(path_open)
        open_item.setPen(QPen(QColor(255, 0, 0), 0.5))
        self.scene.addItem(open_item)
        close_item = QGraphicsPathItem(path_close)
        close_item.setPen(QPen(QColor(0, 0, 255), 0.5))
        self.scene.addItem(close_item)
        center_item = QGraphicsPathItem(path_center)
        center_item.setPen(QPen(QColor(125, 0, 125), 0.5))
        self.scene.addItem(center_item)
        # self.ui.draw_route.setStyleSheet("color: black;")
        df["location"] = in_or_out
        csv_new_path = os.path.join(self.csv_path,self.ID+"_new.csv")
        # print(csv_new_path)
        df.to_csv(csv_new_path)
        self.df = df
        self.ui.state.setText("drawing finish ！！！")



    def draw_heatmap(self):
        # 模拟一些数据来创建热图
        self.scene_heatmap.addPixmap(self.pixmap)
        heatmap, xedges, yedges = np.histogram2d(self.df['X'], self.df['Y'], bins=200,range=[[0, self.pixmap.width()], [0, self.pixmap.height()]])
        heatmap = gaussian_filter(heatmap, sigma=3)  # 应用高斯模糊，使得热图更平滑
        # self.pixmap.height()
        extent = [0, self.pixmap.width(), 0, self.pixmap.height()]
        # print(self.pixmap.width())

        # 使用 Matplotlib 绘制热图
        fig, ax = plt.subplots()
        ax.imshow(heatmap.T, extent=extent, origin='upper', cmap='jet', alpha=0.7)
        ax.set_xticks([])  # 移除 x 轴刻度
        ax.set_yticks([])  # 移除 y 轴刻度
        # plt.colorbar(ax.imshow(heatmap.T, extent=extent, origin='lower', cmap='jet', alpha=0.7), shrink=0.6)
        plt.subplots_adjust(left=0, right=1, top=1, bottom=0)
        # 将 matplotlib 图保存为 QPixmap
        buf = BytesIO()
        plt.savefig(buf, format='png')
        plt.close()
        # plt.savefig(r"D:\UI\new.png")
        buf.seek(0)
        qimage = QImage.fromData(buf.getvalue())
        pixmap2 = QPixmap.fromImage(qimage)

        # 将热图添加到 QGraphicsScene 中
        pixmap_item = QGraphicsPixmapItem(pixmap2)
        pixmap_item.setOpacity(0.8)
        self.scene_heatmap.addItem(pixmap_item)

        # self.white_polygon_item = QGraphicsPolygonItem(self.new_polygon)
        # white_pen = QPen(QColor(255, 255, 255))  # 创建白色色边框
        # white_pen.setWidth(2.5)  # 设置边框宽度
        # self.white_polygon_item.setPen(white_pen)  # 设置边框颜色
        # # self.red_polygon_item.setBrush(QColor(255, 0, 0, 150))  # 设置填充颜色为红色

        # # 将红色多边形添加到场景中
        # self.scene_heatmap.addItem(self.white_polygon_item)
        self.ui.graphicsView.setScene(self.scene_heatmap)
    
    def open_pic_save_path(self):

        if not self.ui.pic_save_path.toPlainText().strip():
            default_pic_path2 = "E:"
            pic_save_path = QFileDialog.getExistingDirectory(self, "Open Directory", default_pic_path2)
            self.ui.pic_save_path.setText(pic_save_path)

    def open_csv_save_path(self):

        if not self.ui.csv_save_path.toPlainText().strip():
            default_csv_save_path2 = "E:"
            csv_save_path = QFileDialog.getExistingDirectory(self, "Open Directory", default_csv_save_path2)
            self.ui.csv_save_path.setText(csv_save_path)


    def save_heatmap(self):
        if not self.ui.pic_save_path.toPlainText().strip():
            QMessageBox.warning(self, "Error", "请输入存图路径。")
        else:
            scene = self.ui.graphicsView.scene()
            # 设置分辨率
            dpi = 300
            scale_factor = dpi / 72  # 默认 72 DPI
            width = int(self.ui.graphicsView.width() * scale_factor)
            height = int(self.ui.graphicsView.height() * scale_factor)

            # 创建 QImage 并设置白色背景
            image = QImage(width, height, QImage.Format_ARGB32)
            image.fill(Qt.white)

            # 设置 DPI
            image.setDotsPerMeterX(int(dpi / 0.0254))
            image.setDotsPerMeterY(int(dpi / 0.0254))

            # 用 QPainter 绘制场景内容到 QImage 上
            painter = QPainter(image)
            painter.setRenderHint(QPainter.Antialiasing)
            scene.render(painter, target=QRectF(0, 0, width, height), source=scene.sceneRect())
            painter.end()
            savepath_tmp = os.path.join(self.ui.pic_save_path.toPlainText().strip(),self.ID+"_heatmap.png")
            image.save(savepath_tmp)
            self.ui.state.setText("Pic of heatmap Exported ！！！")


          
    def export_data(self):
        self.ui.state.setText("Csv files start ！！！")
        QApplication.processEvents()  # 立即更新界面
        all_dist = []
        for index, row in self.df.iterrows(): 
            if index !=0:
                x0 = self.df.iloc[index-1,:]["X"]
                y0 = self.df.iloc[index-1,:]["Y"]
                x = row['X']
                y = row['Y']
                dist = ((x-x0)**2+(y-y0)**2)**0.5
                all_dist.append(dist)
        df_all = self.df.drop(index=0)
        df_all["pixel_dist"] = all_dist
        pixel2lenth = self.pixel2lenth
        df_all["actual_dist"] = df_all["pixel_dist"]*pixel2lenth
        time = 60*int(self.ui.total_time.toPlainText())
        freq = len(df_all)/time
        df_all["velocity"] = df_all["actual_dist"]*freq

        s1 = df_all.groupby('location')['velocity'].mean()
        s2 = df_all.groupby('location')['actual_dist'].sum()
        s3 =  df_all.groupby('location').size()/freq
        s3.name="time"
        s4 = df_all[df_all['velocity'] == 0].groupby('location').size()/freq
        s4.name="immobility time"
        dfdata_sep = pd.concat([s1,s2,s3,s4],axis=1)
        dfdata_sep["file"] = self.ID

        df_dict = {}
        df_dict["file"] = self.ID
        df_dict["total_dist"] = df_all["actual_dist"].sum()
        df_dict["velocity"] = df_all["velocity"].mean()
        df_dict["immobility time"] = len(df_all[df_all['velocity'] == 0])/freq
        df_dict["open"] = dfdata_sep.loc["open","time"]
        df_dict["close"] = dfdata_sep.loc["close","time"]
        df_dict["center"] = dfdata_sep.loc["center","time"]
        dfdata_all = pd.DataFrame([df_dict])
        if not self.ui.csv_save_path.toPlainText().strip():
            QMessageBox.warning(self, "Error", "请输入存图路径。")
        else:
            sep_path = os.path.join(self.ui.csv_save_path.toPlainText().strip(),self.ID+"_sep.csv")
            all_path = os.path.join(self.ui.csv_save_path.toPlainText().strip(),self.ID+"_all.csv")
            dfdata_sep.to_csv(sep_path)
            dfdata_all.to_csv(all_path)

        import json
        jsonpath_small = os.path.join(self.ui.csv_save_path.toPlainText().strip(),self.ID+"_open_points.json")
        # print(self.new_points)
        open_points = [{"x": p.x(), "y": p.y()} for p in self.open_points]
        with open(jsonpath_small, 'w') as f:
            json.dump(open_points, f)

        jsonpath_big = os.path.join(self.ui.csv_save_path.toPlainText().strip(),self.ID+"_close_points.json")
        close_points = [{"x": p.x(), "y": p.y()} for p in self.close_points]
        with open(jsonpath_big, 'w') as f:
            json.dump(close_points, f)
            # json.dump(self.new_points,f)

        self.ui.state.setText("Csv files Exported ！！！")
        # 改变标签的颜色
        

    def save_route(self):
        if not self.ui.pic_path.toPlainText().strip():
            QMessageBox.warning(self, "Error", "请输入存图路径。")
        else:        

            scene = self.ui.graphicsView.scene()
            # 设置分辨率
            dpi = 300
            scale_factor = dpi / 72  # 默认 72 DPI
            width = int(self.ui.graphicsView.width() * scale_factor)
            height = int(self.ui.graphicsView.height() * scale_factor)

            # 创建 QImage 并设置白色背景
            image = QImage(width, height, QImage.Format_ARGB32)
            image.fill(Qt.white)

            # 设置 DPI
            image.setDotsPerMeterX(int(dpi / 0.0254))
            image.setDotsPerMeterY(int(dpi / 0.0254))

            # 用 QPainter 绘制场景内容到 QImage 上
            painter = QPainter(image)
            painter.setRenderHint(QPainter.Antialiasing)
            scene.render(painter, target=QRectF(0, 0, width, height), source=scene.sceneRect())
            painter.end()
            savepath_tmp = os.path.join(self.ui.pic_path.toPlainText().strip(),self.ID+"_route.png")
            image.save(savepath_tmp)
            self.ui.state.setText("Pic of routes Exported ！！！")


if __name__ == "__main__":
    app = QApplication([])
    mainWin = MainWindow()
    mainWin.show()
    sys.exit(app.exec())


